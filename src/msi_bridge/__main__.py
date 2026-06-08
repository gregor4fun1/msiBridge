def main() -> None:
    import multiprocessing

    import uvicorn

    # Safety for frozen builds; we never spawn workers/reload, so this is a no-op
    # at runtime but guards against accidental subprocess re-exec.
    multiprocessing.freeze_support()

    from msi_bridge.config import settings
    from msi_bridge.main import app

    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_config=None,   # keep our root file handler; don't let uvicorn touch stdio
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
