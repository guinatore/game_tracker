from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()


from backend.api import api_router

app.include_router(api_router)


# Allow the back to serve the frontend files
# They can all be accessed from the root of the website
app.mount("/", StaticFiles(directory="./frontend", html=True), name="frontend")
