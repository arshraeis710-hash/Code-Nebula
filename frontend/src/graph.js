import cytoscape from 'cytoscape';










const GRAPH_CONFIG = {



  minZoom: 0.3,

  maxZoom: 2.5,



  wheelSensitivity: 0.30,



  initialFitPadding: 75,

  navigationFitPadding: 60,



  animationDuration: 350,

  layoutAnimationDuration: 650,



};





const HIGHLIGHT_CLASSES = [

  'faded',

  'active-node',

  'incoming-neighbor',

  'outgoing-neighbor',

  'dependency-incoming',

  'dependency-outgoing',

  'impact-selected-node',

  'impact-direct-node',

  'impact-transitive-node',

  'impact-route-edge',

  'impact-direct-edge',

  'impact-transitive-edge',

].join(' ');










function prepareNodes(nodes) {



  return nodes.map((node) => {



    const fanIn = node.fan_in ?? 0;

    const fanOut = node.fan_out ?? 0;



    const isInCycle = Boolean(node.is_in_cycle);



    const size = Math.max(

      32,

      Math.min(64, 32 + fanIn * 2 + fanOut)

    );



    let color = '#123348';

    let borderColor = '#00dff5';



    if (isInCycle) {



      color = '#48233d';

      borderColor = '#ff3cac';



    } else if (fanIn >= 3) {



      color = '#30295a';

      borderColor = '#a78bfa';



    }



    return {



      data: {



        ...node,



        id: node.module_name,



        label: node.label || node.module_name,



        nodeSize: size,



        nodeColor: color,



        borderColor,



      },



    };



  });



}










function prepareEdges(edges) {



  return edges.map((edge, index) => ({



    data: {



      id: `dependency-${index}`,



      source: edge.source,



      target: edge.target,



      importCount: edge.import_count ?? 1,



      importedNames: edge.imported_names ?? [],



    },



  }));



}










function getGraphStyles() {



  return [



    {

      selector: 'node',



      style: {



        'background-color': 'data(nodeColor)',

        'border-color': 'data(borderColor)',

        'border-width': 2,



        width: 'data(nodeSize)',

        height: 'data(nodeSize)',



        label: 'data(label)',



        color: '#e5f7ff',



        'font-family': 'Inter, sans-serif',

        'font-size': 10,

        'font-weight': 500,



        'text-valign': 'bottom',

        'text-halign': 'center',

        'text-margin-y': 9,



        'text-outline-width': 2,

        'text-outline-color': '#080b14',

        'shadow-blur': 15,
        'shadow-color': '#00dff5',
        'shadow-opacity': 0.30,
        'shadow-offset-x': 0,
        'shadow-offset-y': 0,

        'overlay-opacity': 0,



        'transition-property':

          'border-width, border-color, background-color, opacity',



        'transition-duration': 180,



      },



    },





    {

      selector: 'node[?is_in_cycle]',



      style: {



        'border-color': '#ff3cac',

        'border-width': 3,



      },



    },





    {

      selector: 'node:selected',



      style: {



        'border-color': '#ffffff',

        'border-width': 4,



        'overlay-color': '#00e5ff',

        'overlay-opacity': 0.15,

        'overlay-padding': 9,



        'z-index': 10,



      },



    },





    {

      selector: 'node.active-node',



      style: {



        'border-color': '#ffffff',

        'border-width': 4,



        'z-index': 20,



      },



    },





    {

      selector: 'node.incoming-neighbor',



      style: {



        'border-color': '#00e5ff',

        'border-width': 3,



        'z-index': 10,



      },



    },





    {

      selector: 'node.outgoing-neighbor',



      style: {



        'border-color': '#ff3cac',

        'border-width': 3,



        'z-index': 10,



      },



    },





    {

      selector: 'node.impact-selected-node',



      style: {



        'border-color': '#ffffff',

        'border-width': 5,



        'background-color': '#123d53',



        'overlay-color': '#00e5ff',

        'overlay-opacity': 0.2,

        'overlay-padding': 13,



        'z-index': 30,



      },



    },





    {

      selector: 'node.impact-direct-node',



      style: {



        'border-color': '#00e5ff',

        'border-width': 4,



        'z-index': 20,



      },



    },





    {

      selector: 'node.impact-transitive-node',



      style: {



        'border-color': '#a78bfa',

        'border-width': 3,



        'z-index': 15,



      },



    },





    {

      selector: 'edge',



      style: {



        width: 1.5,



        'line-color': '#29465d',

        'target-arrow-color': '#75a9c6',



        'target-arrow-shape': 'triangle',

        'arrow-scale': 0.8,



        'curve-style': 'bezier',



        opacity: 0.48,



        'transition-property':

          'opacity, line-color, width, target-arrow-color',



        'transition-duration': 180,



      },



    },





    {

      selector: 'edge[importCount > 1]',



      style: {



        width: 2.5,

        opacity: 0.7,



      },



    },





    {

      selector: 'edge.dependency-incoming',



      style: {



        'line-color': '#00e5ff',

        'target-arrow-color': '#00e5ff',



        width: 3,

        opacity: 1,



        'z-index': 10,



      },



    },





    {

      selector: 'edge.dependency-outgoing',



      style: {



        'line-color': '#ff3cac',

        'target-arrow-color': '#ff3cac',



        width: 3,

        opacity: 1,



        'z-index': 10,



      },



    },





    {

      selector: 'edge.impact-route-edge',



      style: {



        width: 3.5,

        opacity: 1,



        'z-index': 20,



      },



    },





    {

      selector: 'edge.impact-direct-edge',



      style: {



        'line-color': '#00e5ff',

        'target-arrow-color': '#00e5ff',



      },



    },





    {

      selector: 'edge.impact-transitive-edge',



      style: {



        'line-color': '#a78bfa',

        'target-arrow-color': '#a78bfa',



      },



    },





    {

      selector: '.faded',



      style: {



        opacity: 0.10,

        'text-opacity': 0.16,



      },



    },



  ];



}










function getForceLayout() {



  return {



    name: 'cose',



    animate: true,



    animationDuration:

      GRAPH_CONFIG.layoutAnimationDuration,



    animationEasing: 'ease-out',



    randomize: true,



    componentSpacing: 110,



    nodeRepulsion: 12000,



    nodeOverlap: 15,



    idealEdgeLength: 145,



    edgeElasticity: 100,



    nestingFactor: 1.2,



    gravity: 0.17,



    numIter: 1200,



    initialTemp: 200,



    coolingFactor: 0.95,



    minTemp: 1.0,



    fit: false,



    padding: GRAPH_CONFIG.initialFitPadding,



    nodeDimensionsIncludeLabels: true,



  };



}










function clearVisualHighlights(cy) {



  cy.elements().removeClass(

    HIGHLIGHT_CLASSES

  );



}










function highlightDependencies(cy, selectedNode) {



  clearVisualHighlights(cy);



  if (!selectedNode || selectedNode.empty()) {

    return;

  }



  cy.elements().addClass('faded');



  const incomingEdges = selectedNode.incomers('edge');



  const outgoingEdges = selectedNode.outgoers('edge');



  const incomingNodes = incomingEdges.sources();



  const outgoingNodes = outgoingEdges.targets();



  selectedNode.closedNeighborhood().removeClass('faded');



  selectedNode.addClass('active-node');



  incomingNodes.addClass('incoming-neighbor');



  outgoingNodes.addClass('outgoing-neighbor');



  incomingEdges.removeClass('faded');



  incomingEdges.addClass('dependency-incoming');



  outgoingEdges.removeClass('faded');



  outgoingEdges.addClass('dependency-outgoing');



}

























function highlightImpact(cy, impactResult) {



  clearVisualHighlights(cy);



  const selectedName = impactResult?.selected_module;



  const affectedModules = (

    impactResult?.affected_modules ?? []

  );



  const selectedNode = cy.getElementById(

    selectedName

  );



  if (selectedNode.empty()) {

    return false;

  }



  // Build a distance lookup.

  const distances = new Map();



  distances.set(selectedName, 0);



  for (const affected of affectedModules) {



    distances.set(

      affected.module_name,

      affected.dependency_distance

    );



  }



  // Dim the unrelated graph.

  cy.elements().addClass('faded');



  // Highlight the selected module.

  selectedNode

    .removeClass('faded')

    .addClass('active-node impact-selected-node');



  // Highlight all affected modules.

  for (const affected of affectedModules) {



    const node = cy.getElementById(

      affected.module_name

    );



    if (node.empty()) {

      continue;

    }



    node.removeClass('faded');



    if (affected.relationship === 'direct') {



      node.addClass('impact-direct-node');



    } else {



      node.addClass('impact-transitive-node');



    }



  }



  // Highlight shortest dependency routes.

  // Original graph direction: importer -> imported module.

  for (const edge of cy.edges()) {



    const sourceDistance = distances.get(

      edge.data('source')

    );



    const targetDistance = distances.get(

      edge.data('target')

    );



    if (

      sourceDistance === undefined ||

      targetDistance === undefined

    ) {

      continue;

    }



    // A shortest path moves from a more distant

    // dependent towards a closer dependency.

    if (sourceDistance === targetDistance + 1) {



      edge.removeClass('faded');



      edge.addClass('impact-route-edge');



      if (sourceDistance === 1) {



        edge.addClass('impact-direct-edge');



      } else {



        edge.addClass('impact-transitive-edge');



      }



    }



  }



  // Keep the selected module visible.

  cy.animate({



    center: {

      eles: selectedNode,

    },



    zoom: Math.max(

      cy.zoom(),

      1.0

    ),



    duration: GRAPH_CONFIG.animationDuration,



    easing: 'ease-out',



  });



  return true;



}










function createEmptyGraphControls(container) {



  container.innerHTML = '';



  return {



    fit() {},



    focusNode() {

      return false;

    },



    clearSelection() {},



    highlightImpact() {

      return false;

    },



    zoomIn() {},



    zoomOut() {},



    getStats() {

      return null;

    },



    destroy() {},



  };



}










export function createDependencyGraph(

  container,

  analysis,

  handlers = {}

) {



  const nodes = analysis?.nodes ?? [];



  const edges = analysis?.edges ?? [];



  if (!container) {



    throw new Error(

      'Graph container was not found.'

    );



  }



  if (

    !Array.isArray(nodes) ||

    !Array.isArray(edges)

  ) {



    throw new TypeError(

      'Invalid dependency graph data.'

    );



  }



  if (nodes.length === 0) {



    return createEmptyGraphControls(container);



  }





  // -------------------------------------------------------

  // PREPARE ELEMENTS

  // -------------------------------------------------------



  const nodeElements = prepareNodes(nodes);



  const edgeElements = prepareEdges(edges);



  container.innerHTML = '';





  // -------------------------------------------------------

  // CREATE CYTOSCAPE INSTANCE

  // -------------------------------------------------------



  const cy = cytoscape({



    container,



    elements: [

      ...nodeElements,

      ...edgeElements,

    ],



    style: getGraphStyles(),



    layout: {

      name: 'preset',

      fit: false,

    },



    minZoom: GRAPH_CONFIG.minZoom,



    maxZoom: GRAPH_CONFIG.maxZoom,



    wheelSensitivity: GRAPH_CONFIG.wheelSensitivity,



    selectionType: 'single',



    boxSelectionEnabled: false,



    autoungrabify: false,



    autounselectify: false,



    hideEdgesOnViewport: false,



    textureOnViewport: false,



  });





  // -------------------------------------------------------

  // SELECTION HANDLING

  // -------------------------------------------------------



  function selectNode(node) {



    if (!node || node.empty()) {

      return;

    }



    cy.nodes().unselect();



    node.select();



    // Selecting another module exits impact mode

    // and restores normal dependency tracing.

    highlightDependencies(cy, node);



    handlers.onNodeSelect?.(

      node.data()

    );



  }





  function clearSelection() {



    cy.nodes().unselect();



    clearVisualHighlights(cy);



    handlers.onBackgroundTap?.();



  }





  // -------------------------------------------------------

  // NODE CLICK

  // -------------------------------------------------------



  cy.on('tap', 'node', (event) => {



    selectNode(event.target);



  });





  // -------------------------------------------------------

  // BACKGROUND CLICK

  // -------------------------------------------------------



  cy.on('tap', (event) => {



    if (event.target === cy) {



      clearSelection();



    }



  });





  // -------------------------------------------------------

  // Keep the visible zoom readout synchronized with wheel and button zoom.
  cy.on('zoom', () => {
    handlers.onZoomChange?.(cy.zoom());
  });

  // INITIAL LAYOUT

  // -------------------------------------------------------



  const initialLayout = cy.layout(

    getForceLayout()

  );



  initialLayout.one('layoutstop', () => {



    if (cy.destroyed()) {

      return;

    }



    requestAnimationFrame(() => {



      if (cy.destroyed()) {

        return;

      }



      cy.resize();



      cy.fit(

        cy.elements(),

        GRAPH_CONFIG.initialFitPadding

      );



      cy.zoom(

        Math.min(

          GRAPH_CONFIG.maxZoom,

          Math.max(

            GRAPH_CONFIG.minZoom,

            cy.zoom()

          )

        )

      );



      handlers.onZoomChange?.(cy.zoom());
      handlers.onLayoutComplete?.();



    });



  });



  initialLayout.run();





  // -------------------------------------------------------

  // RESPONSIVE RESIZING

  // -------------------------------------------------------



  let resizeFrame = null;



  const resizeObserver = new ResizeObserver(() => {



    if (resizeFrame !== null) {

      cancelAnimationFrame(resizeFrame);

    }



    resizeFrame = requestAnimationFrame(() => {



      resizeFrame = null;



      if (cy.destroyed()) {

        return;

      }



      cy.resize();



    });



  });



  resizeObserver.observe(container);





  // -------------------------------------------------------

  // EXPOSE GRAPH CONTROLS

  // -------------------------------------------------------



  return {





    fit() {



      if (cy.destroyed()) {

        return;

      }



      cy.animate({



        fit: {

          eles: cy.elements(),

          padding: GRAPH_CONFIG.navigationFitPadding,

        },



        duration: GRAPH_CONFIG.animationDuration,



        easing: 'ease-out',



      });



    },





    focusNode(moduleName) {



      if (cy.destroyed()) {

        return false;

      }



      const node = cy.getElementById(moduleName);



      if (node.empty()) {

        return false;

      }



      selectNode(node);



      cy.animate({



        center: {

          eles: node,

        },



        zoom: Math.max(

          cy.zoom(),

          1.15

        ),



        duration: GRAPH_CONFIG.animationDuration,



        easing: 'ease-out',



      });



      return true;



    },





    clearSelection() {



      if (cy.destroyed()) {

        return;

      }



      clearSelection();



    },





    // -----------------------------------------------------

    // NEW: HIGHLIGHT IMPACT ANALYSIS

    // -----------------------------------------------------



    highlightImpact(impactResult) {



      if (cy.destroyed()) {

        return false;

      }



      return highlightImpact(

        cy,

        impactResult

      );



    },





    zoomIn() {



      if (cy.destroyed()) {

        return;

      }



      cy.zoom({



        level: Math.min(

          GRAPH_CONFIG.maxZoom,

          cy.zoom() * 1.25

        ),



        renderedPosition: {

          x: container.clientWidth / 2,

          y: container.clientHeight / 2,

        },



      });



    },





    zoomOut() {



      if (cy.destroyed()) {

        return;

      }



      cy.zoom({



        level: Math.max(

          GRAPH_CONFIG.minZoom,

          cy.zoom() / 1.25

        ),



        renderedPosition: {

          x: container.clientWidth / 2,

          y: container.clientHeight / 2,

        },



      });



    },





    getStats() {



      if (cy.destroyed()) {

        return null;

      }



      return {



        nodes: cy.nodes().length,



        edges: cy.edges().length,



        zoom: cy.zoom(),



        selectedModule:

          cy.nodes(':selected').first().data()?.module_name ?? null,



      };



    },





    destroy() {



      resizeObserver.disconnect();



      if (resizeFrame !== null) {

        cancelAnimationFrame(resizeFrame);

      }



      if (!cy.destroyed()) {

        cy.destroy();

      }



    },



  };



}
