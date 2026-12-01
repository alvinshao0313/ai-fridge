# AI Fridge

Open-source household food inventory management for WeChat and Alipay mini-programs.

## V0.1

- Batch-based inventory; batches are never merged.
- Count and weight are independent measurements.
- A batch can be split across storage lots.
- Stock changes are recorded as immutable events.
- Reversals create compensating events.
- Freshness estimates are separate from food-safety decisions.

## Backend

The backend is a FastAPI modular monolith using SQLAlchemy and PostgreSQL. SQLite is supported for local tests.

See `backend/README.md` for setup instructions.

## License

MIT for source code. Third-party food datasets and storage guidance retain their own licensing and attribution requirements.
