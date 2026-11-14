# UCP read-path notes

This document no longer contains static analysis of the UCP application. The
user has not authorized reverse engineering the installer or application
internals, so those findings are not used as evidence or implementation
guidance.

Use [control coverage](control-coverage.md) for the current evidence based on
public Decimator manuals, the open-source `decimctl` project, and observed
hardware behavior. In particular, the MD-HX V2 manual does not list Genlock,
and `decimctl`'s MD-HX V2 register layout has no Genlock field.
