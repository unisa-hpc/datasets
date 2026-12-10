# Copyright (c) 2026 University of Salerno
# SPDX-License-Identifier: Apache-2.0

"""Download SNAP hypergraphs and write them in the formats read by SYgraph.

SNAP publishes hypergraphs as community files (``*.cmty.txt.gz``): one hyperedge per line, given as the
whitespace-separated ids of its vertices. SYgraph (``sygraph::io::incidence``) reads three formats, chosen by extension:

- ``hgr``  (``<name>.hgr``):  hMETIS text. Header ``m n`` (hyperedges, vertices), then one line per hyperedge with
  1-based vertex ids.
- ``pins`` (``<name>.pins``): COO pin list. Header ``n m p`` (vertices, hyperedges, pins), then ``p`` lines ``v e`` with
  0-based ids.
- ``mtx``  (``<name>.mtx``):  rectangular MatrixMarket ``coordinate pattern general`` incidence matrix; rows are
  vertices, columns are hyperedges, 1-based.

SNAP vertex ids are not contiguous, so the vertices that appear in at least one hyperedge are renumbered 0..n-1 in
increasing order of their SNAP id. Hyperedges keep the order of the file. A vertex listed twice in a hyperedge is kept
once (a hyperedge is a set), and empty lines are skipped: hMETIS cannot represent an empty hyperedge.
"""

import gzip
import os
import shutil
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, TextIO

import requests
from tqdm import tqdm

from _utils.errors import DownloadError

HYPERGRAPH_FORMATS = ('hgr', 'pins', 'mtx')
DEFAULT_HYPERGRAPH_FORMATS = ('hgr',)
SOURCE_SUFFIX = '.cmty.txt.gz'


@dataclass
class HypergraphStats:
  vertices: int
  hyperedges: int
  pins: int


def hypergraph_output_path(folder: str, name: str, fmt: str) -> str:
  return os.path.join(folder, f'{name}.{fmt}')


def source_path(folder: str, name: str) -> str:
  return os.path.join(folder, f'{name}{SOURCE_SUFFIX}')


def _open_text(path: str) -> TextIO:
  if path.endswith('.gz'):
    return gzip.open(path, 'rt')
  return open(path, 'r')


def read_communities(path: str) -> Iterator[List[int]]:
  """Yields each non-empty hyperedge of a SNAP community file as a sorted list of distinct SNAP vertex ids."""
  with _open_text(path) as file:
    for lineno, line in enumerate(file, start=1):
      line = line.strip()
      if not line or line[0] == '#':
        continue
      try:
        ids = {int(token) for token in line.split()}
      except ValueError as exc:
        raise ValueError(f'{path}:{lineno}: malformed hyperedge: {exc}') from exc
      if ids:
        yield sorted(ids)


def _scan(path: str):
  vertices = set()
  hyperedges = 0
  pins = 0
  for edge in read_communities(path):
    vertices.update(edge)
    hyperedges += 1
    pins += len(edge)
  return vertices, hyperedges, pins


class _Writer:
  def __init__(self, path: str):
    self.final_path = path
    self.tmp_path = path + '.part'
    self.file = open(self.tmp_path, 'w')

  def commit(self):
    self.file.close()
    os.replace(self.tmp_path, self.final_path)

  def abort(self):
    self.file.close()
    if os.path.exists(self.tmp_path):
      os.remove(self.tmp_path)


def _header(fmt: str, stats: HypergraphStats) -> str:
  n, m, p = stats.vertices, stats.hyperedges, stats.pins
  if fmt == 'hgr':
    return f'% SNAP hypergraph: {m} hyperedges, {n} vertices, {p} pins\n{m} {n}\n'
  if fmt == 'pins':
    return f'% SNAP hypergraph: vertex hyperedge (0-based)\n{n} {m} {p}\n'
  if fmt == 'mtx':
    return ('%%MatrixMarket matrix coordinate pattern general\n'
            '% SNAP hypergraph incidence matrix: rows are vertices, columns are hyperedges\n'
            f'{n} {m} {p}\n')
  raise ValueError(f'Unknown hypergraph format "{fmt}"')


def _write_edge(fmt: str, file: TextIO, e: int, edge: Sequence[int]):
  if fmt == 'hgr':
    file.write(' '.join(str(v + 1) for v in edge))
    file.write('\n')
  elif fmt == 'pins':
    file.writelines(f'{v} {e}\n' for v in edge)
  else:
    col = e + 1
    file.writelines(f'{v + 1} {col}\n' for v in edge)


def convert_communities(source: str, folder: str, name: str, formats: Iterable[str]) -> HypergraphStats:
  """Writes the hypergraph of a SNAP community file in each requested format; returns its size.

  Each output is written to a temporary ``.part`` file and renamed when complete, so an interrupted run leaves no
  truncated output behind.
  """
  formats = list(dict.fromkeys(formats))
  unknown = [f for f in formats if f not in HYPERGRAPH_FORMATS]
  if unknown:
    raise ValueError(f'Unknown hypergraph format(s): {", ".join(unknown)} (available: {", ".join(HYPERGRAPH_FORMATS)})')
  if not formats:
    raise ValueError('No hypergraph format requested')

  print(f'Scanning {source}...')
  vertices, hyperedges, pins = _scan(source)
  remap: Dict[int, int] = {v: i for i, v in enumerate(sorted(vertices))}
  del vertices
  stats = HypergraphStats(vertices=len(remap), hyperedges=hyperedges, pins=pins)

  writers = {fmt: _Writer(hypergraph_output_path(folder, name, fmt)) for fmt in formats}
  try:
    for fmt, writer in writers.items():
      writer.file.write(_header(fmt, stats))
    for e, edge in enumerate(tqdm(read_communities(source), total=hyperedges, desc=f'Writing {"/".join(formats)}', unit=' hyperedges')):
      local = [remap[v] for v in edge]
      for fmt, writer in writers.items():
        _write_edge(fmt, writer.file, e, local)
  except BaseException:
    for writer in writers.values():
      writer.abort()
    raise
  for writer in writers.values():
    writer.commit()
  return stats


def _download_file(url: str, path: str, name: str):
  tmp_path = path + '.part'
  try:
    with requests.get(url, stream=True, timeout=60) as response:
      response.raise_for_status()
      total = int(response.headers.get('content-length', 0))
      folder = os.path.dirname(os.path.abspath(path))
      if total and shutil.disk_usage(folder).free < total:
        raise OSError('Not enough space in the specified download directory.')
      with open(tmp_path, 'wb') as file, tqdm(total=total or None, unit='B', unit_scale=True, desc=name) as bar:
        for chunk in response.iter_content(chunk_size=1 << 20):
          file.write(chunk)
          bar.update(len(chunk))
    os.replace(tmp_path, path)
  except BaseException:
    if os.path.exists(tmp_path):
      os.remove(tmp_path)
    raise


def download_hypergraph(name: str,
                        url: str,
                        folder: str,
                        formats: Iterable[str] = DEFAULT_HYPERGRAPH_FORMATS,
                        *,
                        confirm: Callable[[str], bool],
                        keep_source: bool = False) -> Optional[HypergraphStats]:
  """Downloads a SNAP community file and converts it to the requested SYgraph hypergraph formats.

  ``confirm(path)`` is asked whether an existing output may be overwritten; formats it declines are skipped. An already
  downloaded source (``<name>.cmty.txt.gz``) is reused, and kept afterwards only with ``keep_source`` or if it was
  there before.
  """
  formats = list(dict.fromkeys(formats))
  try:
    os.makedirs(folder, exist_ok=True)
    formats = [fmt for fmt in formats if confirm(hypergraph_output_path(folder, name, fmt))]
    if not formats:
      print(f'Skipped download for {name}')
      return None

    src = source_path(folder, name)
    had_source = os.path.isfile(src)
    if had_source:
      print(f'Reusing {src}')
    else:
      _download_file(url, src, name)

    try:
      stats = convert_communities(src, folder, name, formats)
    finally:
      if not keep_source and not had_source and os.path.exists(src):
        os.remove(src)

    print(f'{name}: {stats.vertices} vertices, {stats.hyperedges} hyperedges, {stats.pins} pins '
          f'-> {", ".join(os.path.basename(hypergraph_output_path(folder, name, f)) for f in formats)}')
    return stats
  except requests.exceptions.RequestException as exc:
    raise DownloadError(f'Failed to download "{name}" from "{url}": {exc}', graph=name) from exc
  except (gzip.BadGzipFile, EOFError) as exc:
    raise DownloadError(f'Invalid gzip archive for "{name}": {exc}', graph=name) from exc
  except ValueError as exc:
    raise DownloadError(str(exc), graph=name) from exc
  except OSError as exc:
    raise DownloadError(f'Filesystem error while downloading "{name}": {exc}', graph=name) from exc
