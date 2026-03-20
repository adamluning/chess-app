from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import chess
import chess.engine

STOCKFISH_PATH = "/usr/games/stockfish"

app = FastAPI()

engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)

class AnalyzeRequest(BaseModel):
    fen: str
    time_ms: int = 100

class AnalyzeResponse(BaseModel):
    move: str

@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest):
    try:
        board = chess.Board(req.fen)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid FEN")
    
    result = engine.play(board, chess.engine.Limit(time=req.time_ms / 1000))

    return AnalyzeResponse(move=result.move.uci())