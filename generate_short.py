import io
import json
import os
import random
import requests
import chess
import chess.svg
import cairosvg
import numpy as np
from PIL import Image, ImageDraw
from moviepy.editor import (
    ImageClip,
    AudioFileClip,
    CompositeAudioClip,
    concatenate_videoclips,
)

# --- Configuration ---
WIDTH, HEIGHT = 1080, 1920
BOARD_SIZE = 960
BOARD_X = (WIDTH - BOARD_SIZE) // 2
BOARD_Y = (HEIGHT - BOARD_SIZE) // 2
MOVE_DURATION = 1.2  # seconds per move
SFX_ROOT = "sfx"     # subfolders: normal, check, sacrifice, mate


def fetch_daily_puzzle():
    """Pulls a fresh tactical puzzle from Lichess every day."""
    resp = requests.get("https://lichess.org/api/puzzle/daily", timeout=15)
    resp.raise_for_status()
    return resp.json()


def pick_random_audio(category):
    """Picks a random .mp3/.wav file from sfx/<category>/ if available."""
    folder = os.path.join(SFX_ROOT, category)
    if not os.path.isdir(folder):
        return None
    files = [
        os.path.join(folder, f)
        for f in os.listdir(folder)
        if f.lower().endswith((".mp3", ".wav"))
    ]
    return random.choice(files) if files else None


def render_frame(board, last_move=None, flipped=False, banner_text=""):
    """Renders the chess board onto a 1080x1920 vertical frame."""
    svg = chess.svg.board(
        board=board,
        size=BOARD_SIZE,
        lastmove=last_move,
        flipped=flipped,
        coordinates=False,
    )
    png_bytes = cairosvg.svg2png(bytestring=svg.encode("utf-8"))
    board_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")

    canvas = Image.new("RGB", (WIDTH, HEIGHT), (18, 18, 22))
    canvas.paste(board_img, (BOARD_X, BOARD_Y))

    if banner_text:
        draw = ImageDraw.Draw(canvas)
        draw.text((WIDTH // 2 - 120, BOARD_Y - 120), banner_text, fill=(255, 215, 0))

    return np.array(canvas)


def detect_event(board, move, moved_piece):
    """Classifies the move to trigger the right meme sound/reaction."""
    if board.is_checkmate():
        return "mate", "#CHECKMATE!"
    if moved_piece and moved_piece.piece_type in (chess.QUEEN, chess.ROOK):
        if board.is_attacked_by(board.turn, move.to_square):
            label = "THE QUEEN!!" if moved_piece.piece_type == chess.QUEEN else "THE ROOK!!"
            return "sacrifice", label
    if board.is_check():
        return "check", "CHECK!"
    return "normal", ""


def build_short():
    data = fetch_daily_puzzle()
    pgn_moves = data["game"]["pgn"].split()
    solution_uci = data["puzzle"]["solution"]
    themes = data["puzzle"].get("themes", [])

    board = chess.Board()
    last_move = None
    for san in pgn_moves:
        last_move = board.push_san(san)

    flipped = board.turn == chess.BLACK
    clips = []

    intro_frame = render_frame(board, last_move=last_move, flipped=flipped, banner_text="FIND THE MOVE")
    clips.append(ImageClip(intro_frame).set_duration(1.8))

    for uci in solution_uci:
        move = chess.Move.from_uci(uci)
        moved_piece = board.piece_at(move.from_square)
        board.push(move)

        event, banner = detect_event(board, move, moved_piece)
        frame = render_frame(board, last_move=move, flipped=flipped, banner_text=banner)

        duration = 2.2 if event == "mate" else MOVE_DURATION
        clip = ImageClip(frame).set_duration(duration)

        audio_path = pick_random_audio(event)
        if audio_path:
            sfx = AudioFileClip(audio_path).subclip(0, min(duration, AudioFileClip(audio_path).duration))
            clip = clip.set_audio(sfx)

        clips.append(clip)

    final_video = concatenate_videoclips(clips, method="compose")

    if os.path.exists("bgm.mp3"):
        bgm = AudioFileClip("bgm.mp3").volumex(0.25).set_duration(final_video.duration)
        if final_video.audio:
            final_video = final_video.set_audio(CompositeAudioClip([final_video.audio, bgm]))
        else:
            final_video = final_video.set_audio(bgm)

    final_video.write_videofile(
        "daily_short.mp4",
        fps=30,
        codec="libx264",
        audio_codec="aac",
        bitrate="1500k",
    )

    tags = " ".join(f"#{t}" for t in themes[:4])
    metadata = {
        "title": f"Can you spot this tactic? #chess #memes #shorts {tags}".strip()[:100],
        "description": "Daily chess tactic from Chessy & Classy.\n#chess #chesspuzzle #chessmemes #shorts",
    }
    with open("metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print("Generated daily_short.mp4 and metadata.json")


if __name__ == "__main__":
    build_short()
