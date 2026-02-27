# Endpoints Directory

## What Changed from Legacy

### Routing System
- **Legacy:** Flask Blueprints
- **New:** FastAPI APIRouter

### Route Definition
```python
# Legacy
@bakery_bp.route('/', methods=['GET'])
def get_bakeries():
    ...

# New
@router.get("/", response_model=List[BakeryResponse])
def get_bakeries(db: Session = Depends(get_db)):
    ...
```

### URL Structure
- **Legacy:** `/bakeries`
- **New:** `/api/v1/bakeries`

### Response Handling
- **Legacy:** `jsonify()` + manual serialization
- **New:** Automatic Pydantic serialization

### Authentication
- **Legacy:** `@jwt_required()` decorator
- **New:** `Depends(get_current_user)` dependency

### Database Access
- **Legacy:** Global `db.session`
- **New:** Injected `db: Session` parameter

## Endpoint Count

Same 6 resource groups, more total endpoints:
- **auth.py** - 6 endpoints (was 4)
- **bakeries.py** - 10 endpoints (was 10)
- **categories.py** - 14 endpoints (was 11)
- **products.py** - 11 endpoints (was 10)
- **reviews.py** - 12 endpoints (was 8)
- **users.py** - 9 endpoints (was 6)

**Total:** 62 endpoints (was 49) - includes backwards compatibility aliases

## Key Differences

1. **Dependency Injection:** Database session passed as parameter
2. **Type Safety:** Request/response types enforced via schemas
3. **Auto Documentation:** OpenAPI/Swagger generated automatically
4. **Async Support:** Can use `async def` for async operations
5. **Backwards Compatibility:** Legacy URL patterns supported via aliases

## Service Layer
- **Legacy:** Separate service files (`bakery_service.py`, etc.)
- **New:** Logic directly in endpoint functions (FastAPI pattern)

## What Stayed the Same

- Same business logic
- Same validation rules
- Same authorization checks
- Same database queries
- Same error handling logic
