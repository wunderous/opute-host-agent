# Cluster formatting oracle

`main.go` (removed in m43 with the Go agent, at e19f8d155f24) copied, verbatim, the pure formatting functions of the pinned Go
kubernetes and cluster domains (ace7013d): `renderHelmChartManifest`,
`HelmValuesYAML`, `clusterAgentConfig`'s marshalling,
`renderClusterAgentInstallScript`, `wrapHostPrivilegedShellBody` and
`k8sAge` (with `now` injected). `expected.json` is its frozen output; the Rust crate
test `clusterops::tests::formatting_matches_go` compares against it.
