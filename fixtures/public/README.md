# Public fixtures

- `sample_v20_wrapped.las` — small LAS 2.0 wrapped-mode sample transcribed during
  the competition window from the public `las_rs` 0.2.1 documentation/test-fixture
  source at <https://docs.rs/crate/las_rs/latest/source/tests/fixtures/v20/sample_v20_wrapped.las>.
  The upstream project is MIT-licensed; the required copyright and permission notice
  is retained in `LICENSE-las_rs.MIT`.

The file is used as a **negative fixture**: it declares ten curves, while each
wrapped record supplies only eight values after the index. DepthProof therefore
reports boundary and grid errors instead of silently repairing the records.
