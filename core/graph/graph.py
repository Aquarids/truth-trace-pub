from core.graph.edge import Edge
from core.graph.node import Node
from core.graph.node import NodeType


class Graph:
    def __init__(self, graph_id, metadata=None):
        self.graph_id = graph_id
        self.metadata = dict(metadata or {})
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, Edge] = {}
        self._outgoing: dict[str, set[str]] = {}
        self._incoming: dict[str, set[str]] = {}

    @property
    def node_count(self):
        return len(self._nodes)

    @property
    def edge_count(self):
        return len(self._edges)

    @property
    def node_ids(self):
        return list(self._nodes.keys())

    @property
    def edge_ids(self):
        return list(self._edges.keys())

    def has_node(self, node_id):
        return node_id in self._nodes

    def has_edge(self, edge_id):
        return edge_id in self._edges

    def add_node(self, node: Node) -> None:
        if node.node_id in self._nodes:
            raise ValueError(f"node already exists: {node.node_id}")
        self._nodes[node.node_id] = node
        self._outgoing.setdefault(node.node_id, set())
        self._incoming.setdefault(node.node_id, set())

    def remove_node(self, node_id) -> Node:
        if node_id not in self._nodes:
            raise KeyError(f"node not found: {node_id}")
        edge_ids = list(self._outgoing.get(node_id, set()) | self._incoming.get(node_id, set()))
        for edge_id in edge_ids:
            if edge_id in self._edges:
                self.remove_edge(edge_id)
        self._outgoing.pop(node_id, None)
        self._incoming.pop(node_id, None)
        return self._nodes.pop(node_id)

    def get_node(self, node_id) -> Node:
        if node_id not in self._nodes:
            raise KeyError(f"node not found: {node_id}")
        return self._nodes[node_id]

    def list_nodes(self) -> list[Node]:
        return list(self._nodes.values())

    def list_claim_nodes(self) -> list[Node]:
        return [node for node in self._nodes.values() if node.node_type == NodeType.CLAIM]

    def list_evidence_nodes(self) -> list[Node]:
        return [node for node in self._nodes.values() if node.node_type == NodeType.EVIDENCE]

    def add_edge(self, edge: Edge) -> None:
        if edge.edge_id in self._edges:
            raise ValueError(f"edge already exists: {edge.edge_id}")
        if edge.source_node_id not in self._nodes:
            raise KeyError(f"source node not found: {edge.source_node_id}")
        if edge.target_node_id not in self._nodes:
            raise KeyError(f"target node not found: {edge.target_node_id}")
        self._edges[edge.edge_id] = edge
        self._outgoing.setdefault(edge.source_node_id, set()).add(edge.edge_id)
        self._incoming.setdefault(edge.target_node_id, set()).add(edge.edge_id)

    def remove_edge(self, edge_id) -> Edge:
        if edge_id not in self._edges:
            raise KeyError(f"edge not found: {edge_id}")
        edge = self._edges.pop(edge_id)
        source_edges = self._outgoing.get(edge.source_node_id)
        if source_edges is not None:
            source_edges.discard(edge_id)
        target_edges = self._incoming.get(edge.target_node_id)
        if target_edges is not None:
            target_edges.discard(edge_id)
        return edge

    def get_edge(self, edge_id) -> Edge:
        if edge_id not in self._edges:
            raise KeyError(f"edge not found: {edge_id}")
        return self._edges[edge_id]

    def list_edges(self) -> list[Edge]:
        return list(self._edges.values())

    def outgoing_edges(self, node_id) -> list[Edge]:
        if node_id not in self._nodes:
            raise KeyError(f"node not found: {node_id}")
        return [self._edges[edge_id] for edge_id in self._outgoing.get(node_id, set())]

    def incoming_edges(self, node_id) -> list[Edge]:
        if node_id not in self._nodes:
            raise KeyError(f"node not found: {node_id}")
        return [self._edges[edge_id] for edge_id in self._incoming.get(node_id, set())]

    def neighbors(self, node_id) -> list[Node]:
        if node_id not in self._nodes:
            raise KeyError(f"node not found: {node_id}")
        neighbor_ids = set()
        for edge in self.outgoing_edges(node_id):
            neighbor_ids.add(edge.target_node_id)
        for edge in self.incoming_edges(node_id):
            neighbor_ids.add(edge.source_node_id)
        return [self._nodes[target_id] for target_id in neighbor_ids]

    def clear(self) -> None:
        self._nodes.clear()
        self._edges.clear()
        self._outgoing.clear()
        self._incoming.clear()

    def to_dict(self):
        return {
            "graph_id": self.graph_id,
            "metadata": dict(self.metadata),
            "nodes": [node.to_dict() for node in self.list_nodes()],
            "edges": [edge.to_dict() for edge in self.list_edges()],
        }

    @classmethod
    def from_dict(cls, data) -> "Graph":
        graph = cls(
            graph_id=data["graph_id"],
            metadata=dict(data.get("metadata", {})),
        )
        for node_data in data.get("nodes", []):
            graph.add_node(Node.from_dict(node_data))
        for edge_data in data.get("edges", []):
            graph.add_edge(Edge.from_dict(edge_data))
        return graph
