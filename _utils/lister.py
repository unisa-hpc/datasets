# Copyright (c) 2025 University of Salerno
# SPDX-License-Identifier: Apache-2.0

mapping = {
  'name': (lambda x: x['name'], False),
  'date': (lambda x: (x.get('metadata') or {}).get('date') or 0, True),
  'nodes': (lambda x: (x.get('structure') or {}).get('nodes') or 0, True),
  # Hypergraphs are ordered by their number of hyperedges.
  'edges': (lambda x: (x.get('structure') or {}).get('edges', (x.get('structure') or {}).get('hyperedges')) or 0, True),
}

FILTERS_OPERATORS = {'=': (lambda a, b: a == b) , '!=': (lambda a, b: a != b), '<': (lambda a, b: a < b), '>': (lambda a, b: a > b), '<=': (lambda a, b: a <= b), '>=': (lambda a, b: a >= b)}

def order_by_edges(graph):
  return graph['structure']['edges']

def find_type(value):
  if value.isdigit():
    return int(value)
  elif value == 'True' or value == 'False':
    return value == 'True'
  return value

def find_field(graph, field):
  structure = graph.get('structure') or {}
  if field in structure:
    return structure[field]
  optional = structure.get('optional') or {}
  if field in optional:
    return optional[field]
  if field in graph:
    return graph[field]
  metadata = graph.get('metadata') or {}
  if field in metadata:
    return metadata[field]

  return None

def process_filter(graphs: list, flt: str):
  operator = None
  for op in FILTERS_OPERATORS.keys():
    if op in flt:
      operator = op
      break
  if operator is None:
    raise ValueError(f"Invalid filter: {flt}")

  field, value = flt.split(operator)
  value = find_type(value)
  
  filtered = []
  for g in graphs:
    op = FILTERS_OPERATORS[operator]
    attr = find_field(g, field)
    if attr is not None and op(attr, value):
      filtered.append(g)
    
  return filtered

def print_graphs(graphs):
  print(f"Avaliable graphs ({len(graphs)}):")
  print()
  for i, info in enumerate(graphs, start=1):
    kind = ' [hypergraph]' if info.get('type') == 'hypergraph' else ''
    print(f"{i}) {info['name']}{kind}")
  print()
  

def list_items(graphs, order_by, desc, filters):
  graphs = list(graphs.values())
  ordered = sorted(graphs, key=mapping[order_by][0], reverse=mapping[order_by][1] if not desc else not mapping[order_by][1])
  
  for filter in filters:
    ordered = process_filter(ordered, filter)
  
  print_graphs(ordered)