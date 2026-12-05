# plan-rerun Specification

## Purpose
Let a recipe that stopped part way finish when run again: a node's preflight read of a resource that does not exist yet runs the node's action (D65).

## Requirements

### Requirement: A preflight read of a resource that does not exist runs the node's action
When the Host Agent reads the effect of a plan node that has an action before acting (its preflight), and admission
refuses that read because no active resource has the URI the read names, the node's effect SHALL be treated as not in
place and the node's action SHALL run (owner decision D65). Every other error from the preflight read SHALL fail the
node. The validation after an action and the validation of a node without an action SHALL NOT change.

#### Scenario: A first run stops part way
- **WHEN** a recipe run applies its first nodes and then fails at a node that creates a resource
- **THEN** the run fails with the earlier nodes applied and that node failed

#### Scenario: The rerun
- **WHEN** the recipe runs again with inputs under which that node succeeds
- **THEN** the earlier nodes are satisfied, the node's preflight finds no such resource and the node runs its action, and the run completes

#### Scenario: A preflight refused for another reason
- **WHEN** a preflight read is refused for any reason other than an absent resource
- **THEN** the node fails, as before
