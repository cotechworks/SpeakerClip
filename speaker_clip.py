import argparse
import csv
import sys
from tqdm import tqdm
from datetime import datetime
from pathlib import Path
import sherpa_onnx as so
import soundfile as sf
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"


def progress(label, total=None):
    return tqdm(desc=label, total=total, file=sys.stdout, ascii=" #",
                mininterval=0.15, bar_format="{desc} {percentage:3.0f}% |{bar:16}| {n_fmt}/{total_fmt} 経過 {elapsed} 残り {remaining}")


def identify(audio, count):
    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=str(MODELS / "sherpa-onnx-pyannote-segmentation-3-0/model.onnx"))),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(MODELS / "embed.onnx")),
        clustering=so.FastClusteringConfig(num_clusters=count),
        min_duration_off=0.1)
    engine = so.OfflineSpeakerDiarization(config)
    with progress("話者識別") as bar:
        def report(done, total):
            if total > 0:
                bar.total = total
                bar.update(done - bar.n)
            return 0

        result = engine.process(audio, callback=report)
    return [(item.start, item.end, item.speaker) for item in result.sort_by_start_time()]


def single_segments(parts, minimum):
    events = {}
    for start, end, who in parts:
        for time, delta in ((start, 1), (end, -1)):
            events.setdefault(time, []).append((who, delta))
    active = {}
    current = None
    for time in sorted(events):
        for who, delta in events[time]:
            active[who] = active.get(who, 0) + delta
            if not active[who]:
                del active[who]
        speaker = next(iter(active)) if len(active) == 1 else None
        if current != speaker:
            if current is not None and time - begin >= minimum:
                yield begin, time, current
            begin, current = time, speaker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", nargs="?")
    parser.add_argument("--speakers", type=int, default=3)
    parser.add_argument("--minimum", type=float, default=1.0)
    parser.add_argument("--no-text", action="store_true")
    parser.add_argument("--language", default="ja")
    args = parser.parse_args()
    if args.speakers < 1 or not args.minimum > 0:
        parser.error("人数と最短秒数は正の値を指定してください")
    if not args.file:
        from tkinter import Tk, filedialog
        root = Tk()
        root.withdraw()
        args.file = filedialog.askopenfilename(title="会話の音声ファイルを選択")
        root.destroy()
        if not args.file:
            return
    print("音声を読み込んでいます...", flush=True)
    audio = decode_audio(args.file, sampling_rate=48000)
    mono = resample_poly(audio, 1, 3)
    print(f"音声 {len(mono)/16000:.1f} 秒。話者識別を開始します。", flush=True)
    clips = list(single_segments(identify(mono, args.speakers), args.minimum))
    if not clips:
        raise SystemExit("指定した長さ以上の単独発話がありません。")
    out = ROOT / "output" / (Path(args.file).stem + datetime.now().strftime("_%Y%m%d_%H%M%S_%f"))
    out.mkdir(parents=True)
    print(out)
    names = {}
    with progress("WAV保存", len(clips)) as bar, (out / "clips.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["ファイル", "開始秒", "終了秒"])
        for i, (a, b, who) in enumerate(clips, 1):
            name = names.setdefault(who, f"Speaker_{len(names)+1:02}")
            path = out / name / f"{i:05}.wav"
            path.parent.mkdir(exist_ok=True)
            sf.write(path, audio[round(a*48000):round(b*48000)], 48000, subtype="PCM_16")
            writer.writerow([path.relative_to(out), round(a, 3), round(b, 3)])
            bar.update(1)
    print(f"{len(names)}人分、{len(clips)}件を保存しました。", flush=True)
    if args.no_text:
        return
    print("文字起こしモデルを読み込んでいます...", flush=True)
    model = WhisperModel("base", device="cpu", compute_type="int8", download_root=str(MODELS))
    with progress("文字起こし", len(clips)) as bar:
        for i, (a, b, who) in enumerate(clips, 1):
            segments, _ = model.transcribe(mono[round(a*16000):round(b*16000)], language=args.language)
            text = "".join(s.text for s in segments).strip()
            (out / names[who] / f"{i:05}.txt").write_text(text, encoding="utf-8")
            bar.update(1)
    print(f"処理完了  {out}")


if __name__ == "__main__":
    main()

