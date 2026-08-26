# Changelog

All notable changes to the Siril port will be documented here.

## 0.1.0-alpha.2 - 2026-08-26

- Refined the Qt interface with stable sidebar sizing, local pass scrolling,
  clearer protection controls, and a fixed preview footer.
- Improved slider tick detail, reset and cancellation controls, spin-box
  arrows, header attribution links, and general ACE-style visual polish.

## 0.1.0-alpha.1 - 2026-08-25

- Established the `siril-port` development branch.
- Pinned ACE 0.9.600 as the current upstream reference, retaining the
  historical 0.9.598 and 0.9.599 artifacts for reproducibility.
- Added the non-commercial attribution and Siril-first validation strategy.
- Bootstrapped the Python package and test configuration.
- Aligned the normal Qt interface with ACE 0.9.599 by keeping algorithm
  selectors internal while preserving their recipe and engine support.
- Added ACE 0.9.600-style preview display state tracking, including stale
  queued-result rejection and a source-safe Before/After view.
- Added global and local contrast controls, star/starless protection, diagnostic
  preview tabs, lasso editing, local pass replay, recipe persistence, and safe
  cancellation.
- Added an independently distributed Acceleroto Siril package layout with
  deterministic ZIP and SHA-256 release artifacts.

## Unreleased

- No changes yet.
