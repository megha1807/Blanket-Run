# Blanket Run

Blanket Run helps a volunteer group turn donated blankets and jackets into coordinated, useful deliveries for nearby shelters. It gives coordinators and volunteers a clear view of what each collection point has in stock, what nearby shelters have requested, and which pickups volunteers have claimed. The core challenge is keeping stock accurate when two volunteers claim the same bundle simultaneously or a shelter's needs change mid-route.

## Design

### Data Model (DynamoDB)

- **`Bundles`**
  - **Key:** `bundleId`
  - **Attributes:** `collectionPoint`, `area`, `itemType`, `quantity`, `status`, `claimedBy`, `requestId`, `needsReview`
- **`Requests`**
  - **Key:** `requestId`
  - **Attributes:** `shelterName`, `area`, `itemType`, `quantityNeeded`, `updatedAt`

### Rules

1. **Derived stock:** Stock is always calculated by summing available bundles, never stored as a separate counter.
2. **Area matching:** "Nearby" means the collection point and shelter share the same `area`.

