import Lake
open Lake DSL

package «delivery-governance» where
  version := v!"0.3.0"
  leanOptions := #[⟨`warningAsError, true⟩]

lean_lib DeliveryGovernance

lean_exe «delivery-governance» where
  root := `Main

lean_exe «toolchain-probe» where
  root := `Tools.ToolchainProbe

lean_exe «proof-audit» where
  root := `Tools.ProofAudit

lean_exe «core-tests» where
  root := `DeliveryGovernance.Tests.Core
