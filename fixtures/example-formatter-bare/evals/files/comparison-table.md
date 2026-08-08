# Exporter comparison

#### Throughput

The new pipeline was measured against the exporter it replaces on the same corpus of forty thousand documents, on the same hardware, with the cache cleared between runs so neither run could be credited with the other's warm index.

| Exporter | Wall clock | Peak memory | Resumable |
| --- | --- | --- | --- |
| Batch exporter | 41 min | 2.1 GB | no |
| Streaming pipeline | 9 min | 340 MB | yes |

#### Caveats

Numbers come from a single machine and a single corpus, so read them as the direction of the difference rather than as figures anyone should quote.
