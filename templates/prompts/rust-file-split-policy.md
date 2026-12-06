# Rust file-split policy (recreated template)

Original guidance written for aitools — inspired by the "split large Rust files
mechanically, under a LOC ceiling" concept. Use when a `.rs` file grows past
your project's limit (suggested default: 400 LOC per module).

## When to split

- The file mixes unrelated top-level items (several `impl` blocks for different
  types, many free functions).
- Reviewers keep losing context scrolling the file.
- `rustc` warning/error spans get hard to attribute.

Do NOT split just because the file is long — one cohesive module is fine.

## How to split (mechanical rules)

1. Split at top-level item boundaries only (`struct`, `enum`, `impl`, `fn`,
   `mod`, `const`, `trait`, `use` groups stay attached to their item).
2. Keep each item's doc comments, `#[attributes]`, and `//` comments attached.
3. Group related items into a new module named after the group
   (`parser.rs`, `ir.rs`, `emit.rs`), re-export the public API from the parent:
   `pub use parser::Parser;`
4. Move shared private helpers into a `util.rs`/`prelude` module rather than
   duplicating them.
5. Keep the LOC ceiling: after the split, no module exceeds the limit; if one
   still does, split again by sub-group.
6. Run `cargo fmt`, `cargo clippy`, and the test suite after every split.

## Agent checklist

- [ ] List top-level items with their line spans before editing
- [ ] Create module files, move items with comments/attributes intact
- [ ] Re-export public items from the original module
- [ ] `cargo fmt && cargo clippy -- -D warnings && cargo test`
- [ ] No module over the LOC ceiling
