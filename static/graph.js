async function drawGraph(containerId) {
  const res = await fetch("/api/graph");
  const data = await res.json();
  const colors = { high: "#1d6fdc", medium: "#6c5ce7", low: "#2ecc71" };

  const nodes = new vis.DataSet(
    data.nodes.map(n => ({
      id: n.id,
      label: n.name.split(" ")[0],
      title: n.name + " — " + n.degree + " connections",
      value: n.degree,
      color: colors[n.level],
    }))
  );
  const edges = new vis.DataSet(data.edges.map(e => ({ from: e.source, to: e.target })));

  new vis.Network(
    document.getElementById(containerId),
    { nodes, edges },
    {
      nodes: { shape: "dot", font: { size: 11 }, scaling: { min: 8, max: 32 } },
      edges: { arrows: "to", color: { color: "#9bb8e8" }, smooth: false },
      physics: { stabilization: true },
      interaction: { hover: true },
    }
  );
  return data;
}