"""Explicitly request one offline quote refresh."""

if __name__ == "__main__":
    from app import create_app
    from backend.app.jobs import refresh

    with create_app().app_context():
        refresh()
