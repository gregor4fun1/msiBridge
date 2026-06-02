def main() -> None:
    import uvicorn
    from msi_bridge.config import settings

    uvicorn.run(
        "msi_bridge.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
