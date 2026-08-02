# MoirAI deployment-ready package

The Flutter frontend and FastAPI backend are configured to run from one Docker
container and one origin. Start with `DEPLOY_CHABOKAN.md`.

Key deployment behavior:

- Flutter API calls use the current site origin.
- FastAPI serves both `/api/...` and the compiled Flutter Web application.
- SQLite and generated reminder images live under `/data` in production.
- API and auth secrets come only from environment variables.
- Production builds do not expose Flutter debug routes.
- All research prompts and reminder-generation prompts are unchanged.
