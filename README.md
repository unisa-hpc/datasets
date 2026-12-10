# Datasets: MatrixMarket to CSR

This repository is used to convert Matrix Market (`.mtx`) graphs into CSR-based binary files.

It also contains a collection of graph datasets gathered from different public sources, including:
- [Network Repository](https://networkrepository.com/index.php)
- [SuiteSparse Matrix Collection](https://sparse.tamu.edu)
- [SNAP](https://snap.stanford.edu/data/) (hypergraphs, see [Hypergraphs](#hypergraphs))

## Repository Structure

- `manager.py`: dataset management CLI (list, download, clean, convert, transform)
- `_utils/`: Python utilities and C++ tools (`converter.cpp`, `transformer.cpp`)
- `_converter/`: built converter/transformer executable outputs
- `library/`: CSR/MatrixMarket parsing and binary I/O headers
- `<dataset-name>/`: dataset folders with `info.yaml`, `.mtx`, and `.bin`
- `<hypergraph-name>/`: hypergraph folders with `info.yaml` (`type: hypergraph`) and `.hgr`, `.pins` or `.mtx`

## Transformation

Transform one dataset (`.mtx` -> `.transformed.mtx`):

```bash
python manager.py transform -y <dataset-name>
```

Typo-compatible alias:

```bash
python manager.py trasform -y <dataset-name>
```

Force rebuild of the transformer before processing:

```bash
python manager.py transform --update -y <dataset-name>
```

Transform all datasets:

```bash
python manager.py transform -a -y
```

Choose one or more transformations (ordered pipeline):

```bash
python manager.py transform --transformations sort -y <dataset-name>
python manager.py transform --transformations symmetrize -y <dataset-name>
python manager.py transform --transformations symmetrize sort -y <dataset-name>
python manager.py transform --transformations symmetrize sort binary -y <dataset-name>
```

The transformer writes `<basename>.transformed.mtx`.
- `sort`: only sorts edges by `(row, col)` ids.
- `symmetrize`: only symmetrizes to undirected form and deduplicates edge pairs.
- `binary`: converts the transformed Matrix Market file to `<basename>.transformed.bin`.
- Default pipeline: `symmetrize sort`.

When `binary` is requested, the transformed `.mtx` is kept by default. To discard it after a successful conversion:

```bash
python manager.py transform --transformations symmetrize sort binary --discard-transformed -y <dataset-name>
```

The binary stage uses the converter executable and can be customized with `--converter-path`.

## Conversion

Convert one dataset:

```bash
python manager.py convert -y <dataset-name>
```

Force rebuild of the converter before conversion:

```bash
python manager.py convert --update -y <dataset-name>
```

Convert all datasets:

```bash
python manager.py convert -a -y
```

The converter reads Matrix Market files and writes CSR binary files compatible with the current library format.

## Hypergraphs

Hypergraph datasets come from the ground-truth communities published by [SNAP](https://snap.stanford.edu/data/#communities)
(`com-Amazon`, `com-DBLP`, `com-Youtube`, `com-LiveJournal`, `com-Orkut`, `com-Friendster`): every community is a
hyperedge. Their folders end in `-communities` and their `info.yaml` sets `type: hypergraph`.

List them:

```bash
python manager.py list -f type=hypergraph
```

`download` fetches the SNAP community file and writes it in the formats read by SYgraph's
`sygraph::io::incidence::fromFile` (it picks the reader from the extension):

| Format | File | Content |
|--------|------|---------|
| `hgr`  | `<name>.hgr`  | hMETIS: header `m n` (hyperedges, vertices), then one line per hyperedge with 1-based vertex ids |
| `pins` | `<name>.pins` | COO pin list: header `n m p` (vertices, hyperedges, pins), then `p` lines `v e`, 0-based |
| `mtx`  | `<name>.mtx`  | rectangular MatrixMarket `coordinate pattern general`: rows are vertices, columns are hyperedges |

```bash
python manager.py download -y com-Orkut-communities                       # .hgr (default)
python manager.py download -y -F hgr pins mtx com-Orkut-communities       # all three formats
python manager.py download -y -F mtx --keep-source com-Amazon-communities # also keep <name>.cmty.txt.gz
```

All formats describe the same hypergraph:
- only the vertices that belong to at least one community are kept, renumbered `0..n-1` in increasing order of their
  SNAP id (so `nodes` in `info.yaml`, the size of the SNAP network, is an upper bound);
- hyperedges keep the order of the SNAP file; empty lines are skipped and a vertex repeated in a hyperedge is kept once;
- the hypergraph is unweighted.

The exact vertex, hyperedge and pin counts are printed at the end of the download. If `<name>.cmty.txt.gz` is already in
the dataset folder it is reused instead of downloaded again. The conversion keeps one id map in memory: for
`com-Friendster-communities` plan for a few GB of RAM.

`convert` and `transform` work on CSR graphs only and refuse hypergraphs; `move` and `clean` handle both.
