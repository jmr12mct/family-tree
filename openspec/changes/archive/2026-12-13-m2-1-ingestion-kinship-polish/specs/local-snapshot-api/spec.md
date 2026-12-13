# Spec Delta

## MODIFIED Requirements

### Requirement: OpenAPI-to-TypeScript Type Parity
The backend OpenAPI specification SHALL deterministically generate `frontend/src/api/schema.d.ts` via `openapi-typescript`, maintaining zero schema drift between backend Pydantic models and frontend TypeScript API types across Milestone 1 and Milestone 2/2.1 schemas (`ExtractedClaim`, `UserResolutions`, `ProposedPersonSummary`, `ProposedUnionSummary`, and inline override contracts).

#### Scenario: Regenerate TypeScript schema without drift
- **WHEN** the OpenAPI export and `openapi-typescript` codegen run against the committed backend and frontend
- **THEN** generated `schema.d.ts` MUST match the committed file with zero diff
