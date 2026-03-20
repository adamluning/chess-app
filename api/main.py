from fastapi import FastAPI, HTTPException, Request, Cookie
from fastapi.responses import Response, HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
import chess
import chess.svg
import requests
import redis
import uuid

redis_client = redis.Redis(
    host='redis',
    port=6379,
    decode_responses=True
)

templates = Jinja2Templates(directory="templates")

ENGINE_URL = "http://chess-engine:9000"

print(f"Using ENGINE_URL={ENGINE_URL}")

app = FastAPI()

class MoveRequest(BaseModel):
    move: str

class MoveResponse(BaseModel):
    engine_move: str
    fen: str
    is_game_over: bool


# Helper functions
def get_session_id(session_id:str | None):
    return session_id or str(uuid.uuid4())

def load_board(session_id: str) -> chess.Board:
    fen = redis_client.get(f"chess:{session_id}")
    return chess.Board(fen) if fen else chess.Board()

def save_board(session_id: str, board: chess.Board):
    redis_client.set(f"chess:{session_id}", board.fen())


# Endpoints
@app.post("/move", response_model=MoveResponse)
def make_move(req: MoveRequest, response: Response, session_id: str | None = Cookie(default=None)):
    session_id = get_session_id(session_id)
    board = load_board(session_id)
    
    try:
        move = chess.Move.from_uci(req.move)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid move format")

    if move not in board.legal_moves:
        raise HTTPException(status_code=400, detail="Illegal move")

    board.push(move)

    if board.is_game_over():
        save_board(session_id, board)
        response.set_cookie("session_id", session_id)
        return MoveResponse(engine_move="", fen=board.fen(), is_game_over=True)
    
    # get engine move
    try:
        engine_resp = requests.post(
            f"{ENGINE_URL}/analyze",
            json = {
                "fen": board.fen(),
                "time_ms": 100
            },
            timeout=1
        )
        engine_resp.raise_for_status()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Engine error: {e}")

    engine_move = engine_resp.json()["move"]
    board.push(chess.Move.from_uci(engine_move))

    save_board(session_id, board)
    response.set_cookie("session_id", session_id)

    response = MoveResponse(engine_move=engine_move, fen=board.fen(), is_game_over=board.is_game_over())
    return response


@app.post("/reset")
def reset_game(response: Response, session_id: str | None = Cookie(default=None)):
    session_id = get_session_id(session_id)

    redis_client.delete(f"chess:{session_id}")
    response.set_cookie("session_id", session_id)
    
    return {"status": "new game started"}


@app.get("/board")
def get_board_image(response: Response, session_id: str | None = Cookie(default=None)):
    session_id = get_session_id(session_id)
    board = load_board(session_id)

    response.set_cookie("session_id", session_id)
    svg = chess.svg.board(board=board)
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})