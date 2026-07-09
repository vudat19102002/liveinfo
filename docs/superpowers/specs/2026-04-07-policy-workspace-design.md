# Policy Workspace Design

## Goal
Nang Policy Management tu usable ky thuat len self-service manager-facing.

## Scope
Them workspace va CRUD rule-level cho manager:
- xem policy workspace
- sua field settings cua policy
- CRUD content filters
- CRUD priority rules
- CRUD editorial rules

## Design
Khong bo import/export YAML hien co. Workspace moi la lop manager-facing bo sung, cho phep thao tac tung rule ma khong can sua file YAML.

## Non-Goals
- khong lam visual editor phuc tap
- khong doi engine evaluate/test policy
