# Release notes

### Version 2.4.0

This release introduces the new export pipeline, which replaces the legacy batch exporter and brings significantly faster throughput for large collections with thousands of documents and attachments.

### Version 2.3.1

Fixed a regression where the sync client would silently drop conflict markers when the same document was edited on two devices within the same five-minute window, leading to lost edits.

```bash
export SYNC_DEBUG=1
sync-client --verify --full
```

### Version 2.3.0

Added support for nested tag hierarchies and improved the search index rebuild time on first launch after an upgrade, which previously could take several minutes on older hardware.
