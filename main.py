from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "the system is working fine the route /hh works!"}