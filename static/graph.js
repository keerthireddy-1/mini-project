async function drawGraph(containerId) {
  const container = document.getElementById(containerId);

  let data;
  try {
    const res = await fetch("/api/graph");
    data = await res.json();
  } catch (err) {
    container.innerText = "Could not load graph data.";
    return;
  }

  // 1. Merge repeated links between the same pair of users
  const pairs = new Map();
  data.edges.forEach(e => {
    const key = e.source + ">" + e.target;
    pairs.set(key, (pairs.get(key) || 0) + 1);
  });

  const degree = {};
  const edgeList = [];
  pairs.forEach((count, key) => {
    const [s, t] = key.split(">").map(Number);
    edgeList.push({ from: s, to: t, count: count });
    degree[s] = (degree[s] || 0) + 1;
    degree[t] = (degree[t] || 0) + 1;
  });

  // 2. High / medium / low by ranking instead of fixed numbers
  const sorted = data.nodes.map(n => degree[n.id] || 0).sort((a, b) => a - b);
  const highCut = sorted[Math.floor(sorted.length * 0.9)] || 0;
  const medCut = sorted[Math.floor(sorted.length * 0.6)] || 0;

  const COLORS = {
    high: { background: "#ef4444", border: "#b91c1c" },
    medium: { background: "#f59e0b", border: "#b45309" },
    low: { background: "#60a5fa", border: "#2563eb" },
  };
  const EDGE_FADED = "rgba(148,163,184,0.12)";
  const EDGE_STRONG = "rgba(30,41,59,0.75)";

  const nodes = new vis.DataSet(
    data.nodes.map(n => {
      const d = degree[n.id] || 0;
      const level = d >= highCut ? "high" : d >= medCut ? "medium" : "low";
      return {
        id: n.id,
        label: level === "high" ? n.name : "",
        title: n.name + " (" + d + " connections)",
        value: d,
        color: COLORS[level],
        level: level,
      };
    })
  );

  const edges = new vis.DataSet(
    edgeList.map((e, i) => ({
      id: i,
      from: e.from,
      to: e.to,
      color: { color: EDGE_FADED, highlight: EDGE_STRONG, hover: EDGE_STRONG },
    }))
  );

  const options = {
    nodes: {
      shape: "dot",
      scaling: { min: 6, max: 26 },
      borderWidth: 1.5,
      font: { size: 12, color: "#1e293b", strokeWidth: 3, strokeColor: "#ffffff" },
    },
    edges: {
      width: 0.6,
      selectionWidth: 1.6,
      arrows: { to: { enabled: true, scaleFactor: 0.35 } },
      smooth: false,
    },
    physics: {
      solver: "forceAtlas2Based",
      forceAtlas2Based: {
        gravitationalConstant: -70,
        centralGravity: 0.01,
        springLength: 130,
        springConstant: 0.05,
        damping: 0.9,
        avoidOverlap: 0.6,
      },
      stabilization: { iterations: 300, updateInterval: 50 },
    },
    interaction: { hover: true, tooltipDelay: 80, hideEdgesOnDrag: true },
  };

  const network = new vis.Network(container, { nodes: nodes, edges: edges }, options);

  // 3. Stop the movement once the layout is settled
  network.once("stabilizationIterationsDone", function () {
    network.setOptions({ physics: false });
    network.fit({ animation: false });
  });

  // 4. Click a user to see only their connections
  function resetEdges() {
    edges.update(edges.getIds().map(id => ({ id: id, color: { color: EDGE_FADED } })));
  }

  network.on("click", function (params) {
    resetEdges();
    if (params.nodes.length) {
      const connected = network.getConnectedEdges(params.nodes[0]);
      edges.update(connected.map(id => ({ id: id, color: { color: EDGE_STRONG } })));
    }
  });
}