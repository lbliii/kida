Added a report-only Furatena seam canary. It installs Furatena's locked
dependencies, replaces only `kida-templates` with the candidate checkout, and
runs the component-seam and packaged-layout tests. The job does not gate a
release, and Furatena's lock stays at `kida-templates` 0.12.0.
