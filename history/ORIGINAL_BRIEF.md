# AETHER — Original Build Brief (Genesis)

> **Provenance:** This is the verbatim original build brief that commissioned
> AETHER Phase 1 (Genesis). It is preserved unedited as the primary source
> document for the project's historical lineage. See `history/HISTORY.md`.

---

Build AETHER Phase 1 (Genesis) as a standalone, GPU-accelerated Semantic Universe Engine. The purpose of this project is not to build another visual editor, IDE, workflow tool, whiteboard, diagramming application, agent framework, or infrastructure dashboard. The purpose is to establish the foundational physics of a semantic universe in which all future systems, agents, applications, databases, workflows, organizations, infrastructure resources, and knowledge structures can emerge from a common set of primitives. The system must operate from the assumption that Identity, Relationship, State, Evolution, and Persistence are the five governing principles of the universe and all functionality must be derived from those principles.

Create a desktop-first web application that launches into a persistent infinite spatial workspace. The workspace shall represent semantic reality rather than graphical content. Every object visible within the workspace must correspond to a semantic entity possessing identity, metadata, relationships, state information, and persistence. The visual representation is not a diagram of the system. The visual representation is the system. The workspace itself becomes the authoritative source of truth.

Architecture shall prioritize portability, sovereignty, performance, persistence, and future scalability. All dependencies should favor local-first, self-hosted, portable, standalone, or embedded deployment models whenever possible. Avoid cloud dependencies, SaaS dependencies, vendor lock-in, remote execution requirements, and externally managed services. The application must remain functional without internet connectivity after installation.

The rendering layer shall be GPU accelerated. Primary target is WebGPU with automatic fallback to WebGL. The rendering engine must support tens of thousands of visible entities and relationships without significant performance degradation. Object rendering, relationship rendering, viewport navigation, zooming, panning, selection highlighting, animation, state visualization, and graph updates should be hardware accelerated. NVIDIA CUDA acceleration should be enabled wherever local AI inference, vector operations, semantic processing, relationship analysis, embedding generation, graph traversal optimization, or future agent execution can benefit from GPU compute. The architecture must preserve a clear separation between rendering acceleration and semantic engine logic.

The initial universe shall contain only five immutable primitive concepts:

Identity.
Relationship.
State.
Evolution.
Persistence.

All future constructs must be expressible through combinations of these primitives.

Implement the Entity Engine as the foundation of the universe. Every entity must possess a globally unique identifier, name, type, purpose, state, metadata, creation history, and relationship registry. Entities must be independently addressable and modifiable. An entity must continue to exist semantically regardless of future manifestation changes. Physical infrastructure, agents, databases, APIs, filesystems, humans, workflows, organizations, memory systems, and future constructs must all inherit from the same underlying entity definition.

Implement the Relationship Engine as a first-class subsystem. Relationships must not be stored merely as metadata attached to entities. Relationships are independent semantic objects possessing their own identifiers, states, metadata, relationship types, creation history, health metrics, and future behavioral capability. Relationship types must include Connected_To, Depends_On, Communicates_With, Hosts, Contains, Uses, Owns, Reports_To, Creates, Observes, and Extends. Additional relationship types must be extensible through configuration.

Implement the State Engine. State represents current reality. States may include Active, Inactive, Learning, Rebuilding, Healthy, Failed, Corrupted, Evolving, Unknown, and Custom. State transitions must be recorded historically. State changes must be visually represented within the workspace using configurable visual indicators.

Implement the Evolution Engine. Evolution represents adaptation, learning, expansion, and refinement. Evolution must preserve continuity of identity while allowing modification of properties, relationships, roles, capabilities, and representations. Evolution must never imply replacement of the underlying entity.

Implement the Persistence Engine as the highest-order system capability. Persistence governs continuity across destruction, recreation, upgrades, migrations, corruption events, hardware changes, and operating system replacement. Identity must survive manifestation loss whenever reconstruction data exists.

Implement the Identity Reconstruction Protocol. Reconstruction begins by recovering identity. Identity recovery must restore entity names, roles, classifications, purposes, and lineage information. Reconstruction must then recover relationships. Reconstruction must then recover knowledge. Reconstruction must then rebuild manifestations. Finally reconstruction must validate persistence by verifying identity continuity. The underlying assumption of the system shall be that manifestations are replaceable while entities persist.

The user interface shall present an infinite zoomable semantic universe. Users must be able to create entities using both conversational input and direct interaction. Example commands include Create Entity Alpha, Create Server Node, Create Database, Connect Alpha To Beta, Show Relationships, Rename Entity, Inspect Entity, Show State, and Display Lineage. Conversational commands must be translated into deterministic semantic operations.

Visual interaction must include pan, zoom, selection, drag movement, grouping, inspection, filtering, search, relationship creation, relationship deletion, metadata editing, and state visualization. All actions must synchronize with the underlying semantic model in real time.

Persistence must be local-first. Use embedded portable storage engines whenever practical. Preference order should be SQLite, DuckDB, embedded graph storage, or equivalent standalone solutions. Avoid requiring external database servers during Phase 1.

Preferred technology profile:

Frontend:
React
TypeScript
Vite

Rendering:
WebGPU
WebGL Fallback

Graph and Spatial Layer:
Cytoscape
Graphology
Custom Spatial Engine
or equivalent high-performance graph technologies

Persistence:
SQLite
DuckDB
Embedded Graph Storage

AI Integration Preparation:
Ollama-compatible local inference
CUDA-capable execution abstraction layer
Vector embedding subsystem
Local semantic indexing

Backend:
Python 3.14
FastAPI
Portable embedded runtime

Packaging:
Standalone portable deployment
Windows-first
No mandatory installation paths
No cloud dependency
No SaaS requirement

Phase 1 success is achieved when a user can open AETHER, enter an empty semantic universe, create entities, establish relationships, assign state, persist the universe, close the application, reopen it later, and observe full continuity of identity and relationships. The user must be able to model a complete semantic system without deploying code, infrastructure, agents, or services. The objective of Genesis is to validate the existence of the AETHER Core Five and establish the foundational physics from which all future universes, systems, agents, clusters, infrastructures, and cognitive environments will emerge.