async function drawGraph(containerId) {
  const container = document.getElementById(containerId);

  if (!container) return;

  let data;

  try {
    const res = await fetch("/api/graph");
    if (!res.ok) throw new Error("Graph API failed");
    data = await res.json();
  } catch (err) {
    container.innerText = "Could not load graph data.";
    console.error(err);
    return;
  }

  if (!data.nodes || !data.edges) {
    container.innerText = "No graph data available.";
    return;
  }

  const pairs = new Map();

  data.edges.forEach(e => {
    const source = e.from ?? e.source;
    const target = e.to ?? e.target;
    const key = source + ">" + target;
    pairs.set(key, (pairs.get(key) || 0) + 1);
  });

  const degree = {};
  const edgeList = [];

  pairs.forEach((count, key) => {
    const [s, t] = key.split(">").map(Number);
    edgeList.push({ from: s, to: t });
    degree[s] = (degree[s] || 0) + 1;
    degree[t] = (degree[t] || 0) + 1;
  });

  const COLORS = {
    high: { background: "#ef4444", border: "#b91c1c" },
    medium: { background: "#f59e0b", border: "#b45309" },
    low: { background: "#60a5fa", border: "#2563eb" },
  };

  const nodes = new vis.DataSet(
    data.nodes.map(n => {
      const label = n.label || n.name || "Node";
      const d = degree[n.id] || 0;

      return {
        id: n.id,
        label: label,
        title: n.title || label,
        value: Math.max(d, 8),
        color: COLORS[n.color ? "low" : "medium"],
        font: { color: "#1e293b" },
      };
    })
  );

  const edges = new vis.DataSet(
    edgeList.map((e, i) => ({
      id: i,
      from: e.from,
      to: e.to,
      color: "#94a3b8",
    }))
  );

  const options = {
    nodes: {
      shape: "dot",
      scaling: { min: 8, max: 26 },
      borderWidth: 2,
      font: { size: 13, color: "#1e293b" },
    },
    edges: {
      width: 1.5,
      arrows: { to: { enabled: true, scaleFactor: 0.35 } },
    },
    physics: {
      stabilization: { iterations: 200 },
    },
    interaction: { hover: true },
  };

  const network = new vis.Network(
    container,
    { nodes, edges },
    options
  );

  network.once("stabilizationIterationsDone", () => {
    network.setOptions({ physics: false });
    network.fit();
  });
}