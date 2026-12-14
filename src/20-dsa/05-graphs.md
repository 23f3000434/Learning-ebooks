# Graphs and Graph Algorithms

## Where we are

Chapter 4 covered trees. This chapter covers graphs, which model any entities and relationships: representations (adjacency list versus matrix), BFS and DFS, topological sort (build systems, task scheduling), shortest paths with weights (Dijkstra, Bellman-Ford), minimum spanning trees, strongly connected components, union-find and flows. Many system problems (dependency resolution, routing in Book 19, Chapter 2, deadlock detection in Book 17, Chapter 3) reduce to these.

Ideas this chapter uses:

- **Vertex and edge**: the entities and the relationships between them.
- **Queue and stack**: FIFO and LIFO structures (Chapter 3), which drive BFS and DFS.
- **Priority queue**: a heap returning the smallest item (Chapter 3), used by Dijkstra.

## The problem

Which services fail if the auth service goes down? In what order must 400 build targets compile? What is the fastest route between two warehouses? Which accounts belong to the same fraud ring? Which microservices form a dependency cycle? All are graph problems: identify the vertices and edges, recognize the problem type, and apply a known algorithm with known cost.

## First principle: model entities as vertices and relationships as edges, then most questions become reachability, ordering, shortest paths, connectivity or flow

## Representations

A graph G = (V, E) has V vertices and E edges, which may be **directed** and/or **weighted**.

| Representation | Memory | Check edge (u, v) | Iterate neighbours | Best for |
|---|---|---|---|---|
| Adjacency list (`dict[node] → list`) | O(V + E) | O(degree) | O(degree) | Sparse graphs (almost all real ones) |
| Adjacency matrix | O(V²) | O(1) | O(V) | Dense graphs, small V, matrix algorithms |
| Edge list | O(E) | O(E) | — | Kruskal's algorithm, input formats |
| CSR (compressed sparse row) | O(V + E), contiguous arrays | O(log degree) if sorted | O(degree), cache-friendly | Large static graphs, graph analytics libraries |

Real graphs are sparse: a social network with 1 billion users and ~200 friends each has 10¹¹ edges; its adjacency matrix would have 10¹⁸ cells.

```python
from collections import defaultdict
graph = defaultdict(list)
for u, v in [("api", "auth"), ("api", "orders"), ("orders", "payments"), ("orders", "db"), ("payments", "db")]:
    graph[u].append(v)                        # directed: u depends on v
```

## Breadth-first search (BFS)

BFS explores in order of distance (number of edges) from the source using a queue. It finds **shortest paths in unweighted graphs**. O(V + E).

```python
from collections import deque

def bfs_shortest_path(graph, start, goal):
    parent = {start: None}
    q = deque([start])
    while q:
        u = q.popleft()
        if u == goal:
            path = []
            while u is not None:
                path.append(u); u = parent[u]
            return path[::-1]
        for v in graph[u]:
            if v not in parent:
                parent[v] = u
                q.append(v)
    return None
```

Uses: degrees of separation ("people you may know" at distance 2), the minimum number of moves in a puzzle, web crawling by depth, finding all services within N hops of a failing one, flood fill in grids, and the level-synchronous traversal in garbage collectors (Cheney's copying collector is a BFS).

**Multi-source BFS** starts with all sources in the queue at distance 0 — e.g., distance from every cell to the nearest hospital, or how many minutes until an infection reaches each node.

**0-1 BFS** handles edges of weight 0 or 1 with a deque (push weight-0 edges to the front) in O(V + E).

## Depth-first search (DFS)

DFS goes as deep as possible before backtracking, using recursion or an explicit stack. O(V + E). Recording entry and exit times reveals the graph's structure.

```python
def has_cycle_directed(graph, nodes):
    WHITE, GREY, BLACK = 0, 1, 2              # unvisited, on the current path, finished
    color = {n: WHITE for n in nodes}
    def visit(u):
        color[u] = GREY
        for v in graph[u]:
            if color[v] == GREY:
                return True                   # back edge → cycle
            if color[v] == WHITE and visit(v):
                return True
        color[u] = BLACK
        return False
    return any(color[n] == WHITE and visit(n) for n in nodes)
```

Uses: cycle detection (circular imports, deadlock detection in wait-for graphs, Terraform/Kubernetes dependency validation), topological sort, connected components, strongly connected components, finding bridges and articulation points (single points of failure in a network), maze generation, and backtracking search.

!!! challenge "Checkpoint: order a build"
    Given a list of packages and dependencies (including one cycle), implement topological sort with Kahn's algorithm, and report the cycle when one exists. You are ready to continue if acyclic inputs give a valid order and the cyclic input reports the packages involved.

## Topological sort

A **topological order** of a directed acyclic graph (DAG) lists vertices so every edge goes from earlier to later. Exists **iff** the graph has no cycle.

**Kahn's algorithm** (repeatedly remove vertices with no incoming edges):

```python
from collections import deque

def topo_sort(nodes, edges):                  # edge (a, b): a must come before b
    indeg = {n: 0 for n in nodes}
    out = {n: [] for n in nodes}
    for a, b in edges:
        out[a].append(b); indeg[b] += 1
    q = deque(n for n in nodes if indeg[n] == 0)
    order = []
    while q:
        n = q.popleft(); order.append(n)
        for m in out[n]:
            indeg[m] -= 1
            if indeg[m] == 0: q.append(m)
    if len(order) != len(nodes):
        raise ValueError("cycle detected")
    return order

topo_sort(["db", "payments", "orders", "api"],
          [("db", "payments"), ("db", "orders"), ("payments", "orders"), ("orders", "api")])
# ['db', 'payments', 'orders', 'api']  — start order for services
```

Real uses: build systems (Make, Bazel, Gradle, Turborepo run tasks in dependency order and in parallel when independent — the queue holds all runnable tasks), package managers resolving install order, spreadsheet recalculation, database migration ordering, data pipeline DAGs (Airflow, Dagster, dbt), Terraform's resource graph, course prerequisites, and instruction scheduling in compilers. The **critical path** (longest path in a weighted DAG, computable in topological order) gives the minimum total time with unlimited parallelism.

## Shortest paths with weights

| Algorithm | Graph | Complexity | Notes |
|---|---|---|---|
| BFS | Unweighted | O(V + E) | |
| **Dijkstra** | Non-negative weights | O((V + E) log V) with a binary heap | The workhorse |
| Bellman–Ford | Negative weights allowed | O(V · E) | Detects negative cycles; used in distance-vector routing (RIP) and currency arbitrage detection |
| DAG shortest path | DAG, any weights | O(V + E) | Relax edges in topological order |
| Floyd–Warshall | All pairs | O(V³) | Small dense graphs |
| **A\*** | Non-negative weights + heuristic | Often far fewer nodes than Dijkstra | Games, maps; heuristic must not overestimate |

```python
import heapq

def dijkstra(graph, src):                     # graph[u] = [(v, weight), ...]
    dist = {src: 0}
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, float("inf")):
            continue                          # stale entry (lazy deletion instead of decrease-key)
        for v, w in graph[u]:
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return dist
```

Dijkstra is correct because, with non-negative weights, the closest unfinished vertex cannot be improved later. With one negative edge it can give wrong answers silently.

Road-network routing at continental scale (Google Maps, OSRM, GraphHopper) answers queries in milliseconds with preprocessing techniques — **contraction hierarchies** and multi-level partitions — that turn a search over millions of nodes into one over a few hundred. OSPF routers run Dijkstra over the link-state database (Book 19, Chapter 2).

## Minimum spanning trees

An MST connects all vertices with minimum total edge weight: cheapest network cabling, clustering (cut the heaviest MST edges to get k clusters), approximation for the traveling salesman problem.

- **Kruskal**: sort edges by weight; add an edge if it connects two different components (checked with union-find). O(E log E).
- **Prim**: grow one tree, always adding the cheapest edge leaving it (heap). O(E log V).

## Union-find (disjoint set union)

Maintains a partition of elements into sets with near-constant-time `find` (which set?) and `union` (merge two sets):

```python
class DSU:
    def __init__(self, n):
        self.parent = list(range(n))
        self.size = [1] * n
    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]   # path halving
            x = self.parent[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb: return False
        if self.size[ra] < self.size[rb]: ra, rb = rb, ra  # union by size
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        return True
```

With union by size and path compression, operations cost O(α(n)) amortized, where α is the inverse Ackermann function — at most 4 for any practical n.

Uses: Kruskal's MST, connected components in streams of edges ("are these two accounts linked through shared devices, cards or addresses?" — fraud rings and identity resolution), percolation, image segmentation, type unification in compilers (Hindley–Milner inference, Book 25), and detecting cycles when adding edges to an undirected graph.

## Connectivity and structure

| Problem | Algorithm | Real use |
|---|---|---|
| Connected components (undirected) | BFS/DFS or union-find, O(V + E) | Clusters of related records, network partitions |
| **Strongly connected components** (directed) | Tarjan's or Kosaraju's, O(V + E) | Groups of mutually dependent modules or services (cyclic dependencies to break); 2-SAT; condensing a graph into a DAG |
| Bridges and articulation points | Tarjan's low-link DFS, O(V + E) | Single points of failure in networks and service graphs |
| Bipartite check | BFS 2-colouring | Matching problems, scheduling conflicts |
| Eulerian path | Hierholzer's algorithm | DNA fragment assembly (de Bruijn graphs), route inspection |

## Flows and matching

**Maximum flow** finds the most "stuff" that can move from source to sink given edge capacities (Edmonds–Karp O(V·E²), Dinic O(V²·E), push–relabel). The max-flow equals the **min cut** — the cheapest set of edges whose removal disconnects source from sink.

Reductions to flow solve many practical problems:

- **Bipartite matching**: assign drivers to riders, reviewers to papers, jobs to machines (Hopcroft–Karp O(E√V)); with costs, the **assignment problem** (Hungarian algorithm, min-cost flow).
- Network capacity planning and finding bottlenecks (min cut).
- Image segmentation (graph cuts).
- Project selection with dependencies.

Production schedulers and logistics systems often formulate these as linear or integer programs and use solvers (Google OR-Tools, Gurobi, HiGHS).

## Graph algorithms at scale

| Need | Tool |
|---|---|
| Graph queries on relationship-rich data (fraud, recommendations, access graphs) | Graph databases: Neo4j (Cypher), Amazon Neptune, TigerGraph; SQL recursive CTEs for moderate depth |
| Whole-graph analytics (PageRank, components) on billions of edges | Pregel-style systems: Apache Spark GraphX/GraphFrames, Apache Giraph; single-machine libraries with CSR (igraph, NetworKit, cuGraph on GPUs) |
| Authorization graphs ("can user U access document D through groups and folders?") | Google Zanzibar-style systems: SpiceDB, OpenFGA, Ory Keto |
| Dependency analysis | Build tools, `npm ls`, `go mod graph`, service maps from tracing data |

**PageRank** illustrates iterative graph computation: each vertex's score is repeatedly set to (1 − d)/N + d × Σ(score of in-neighbour / its out-degree), with damping d ≈ 0.85, until convergence. Variants rank web pages, detect influential accounts, and prioritize which dependencies to audit.

Recursive SQL for moderate graphs:

```sql
-- all services transitively depended on by 'api'
WITH RECURSIVE deps(name, depth) AS (
  SELECT callee, 1 FROM calls WHERE caller = 'api'
  UNION
  SELECT c.callee, d.depth + 1 FROM calls c JOIN deps d ON c.caller = d.name WHERE d.depth < 10
)
SELECT name, min(depth) FROM deps GROUP BY name ORDER BY 2;
```

## Recognizing graph problems

| Clue in the problem | Likely approach |
|---|---|
| "Minimum number of steps/moves" (unweighted) | BFS |
| "Order respecting dependencies", "can all be completed" | Topological sort / cycle detection |
| "Cheapest/fastest route" with weights | Dijkstra (A\* with a good heuristic) |
| "Are X and Y connected", "number of groups", merging sets over time | Union-find or BFS/DFS |
| "Connect everything at minimum cost" | MST |
| "Assign A's to B's" | Bipartite matching / flow |
| Grid with obstacles | Implicit graph: cells are vertices, neighbours are edges |
| States of a puzzle or system | Implicit graph of states; BFS or A\* |

## What comes next

Graphs are explored with recursion and search. Chapter 6 covers sorting (how real library sorts work), searching, recursion and backtracking.

!!! summary "Chapter summary"
    - Represent sparse graphs with adjacency lists (CSR for large static graphs).
    - BFS gives unweighted shortest paths and level traversals; DFS gives cycle detection, components, bridges and topological orders.
    - Kahn's topological sort drives build systems, migrations and pipeline DAGs; critical paths bound parallel completion time.
    - Dijkstra (non-negative), Bellman–Ford (negative edges), DAG relaxation and A\* cover shortest paths; huge road networks use contraction hierarchies.
    - Union-find gives near-O(1) set merging for components, Kruskal and fraud-ring detection.
    - SCCs, bridges, flows, cuts and matching solve dependency, reliability and assignment problems; at scale use graph databases, Pregel-style systems or Zanzibar-style authorization services.

!!! exercise "Exercises"
    1. Parse your project's import graph (e.g., `madge` for JavaScript, `pydeps` for Python) and find cycles with DFS and SCCs with Tarjan's algorithm.
    2. Implement a parallel task runner that executes a DAG of tasks with at most 4 running at a time, using Kahn's algorithm.
    3. Use Dijkstra to compute travel times on a city graph from OpenStreetMap data (e.g., via `osmnx`), then implement A\* with straight-line distance and compare nodes explored.
    4. Group 1 million "account shares device/card/email" edges into fraud clusters with union-find, and report the 10 largest clusters.
    5. Solve a driver–rider assignment with costs using the Hungarian algorithm (`scipy.optimize.linear_sum_assignment`) and compare with a greedy assignment.

!!! quiz "Quiz"
    1. Why does Dijkstra's algorithm fail with negative edge weights?
    2. What is the complexity of Dijkstra with a binary heap, and when is a plain array better?
    3. How does union-find with path compression and union by rank detect whether two nodes are connected, and how fast is it?
    4. When would you store a graph as an adjacency matrix?
    5. How would you find the shortest path in a grid where some cells cost 0 to enter and others cost 1?
