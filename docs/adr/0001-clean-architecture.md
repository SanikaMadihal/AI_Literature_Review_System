# ADR 0001: Clean Architecture

## Context
The platform coordinates several database managers, machine learning services, and front-end rendering engines. In typical web architectures, business workflows are tightly coupled to framework-specific dependencies (such as FastAPI router models or SQLAlchemy schemas), which decreases code testability and limits future flexibility.

## Decision
We organize the code into Domain, Application, Infrastructure, and Presentation layers. The intended principle is that application and domain policy should depend on abstractions rather than infrastructure details, with infrastructure adapters implementing the relevant interfaces.

The implementation follows this structure but does not enforce the dependency rule consistently: some application use cases import concrete infrastructure classes directly. The architecture is therefore a guiding direction, not a claim that dependencies currently flow strictly inward.

## Consequences
- Business use cases (e.g. review generation) can be unit-tested using mock structures without launching database containers.
- Interfaces provide seams for substituting infrastructure implementations where they are used.
- Direct infrastructure imports in some use cases make those paths more coupled and can require additional changes when an adapter changes.
- Separate domain entities, DTOs, and persistence records introduce some boilerplate.
