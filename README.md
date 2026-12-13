# SpeakerClip

会話の録音から、1人だけが話していると推定した区間を切り出し、話者ごとに WAV と文字起こしを保存する Windows 用ツールです。初期設定は **3人・日本語・1秒以上** です。

## セットアップ済みのPCで使う

1. `Start.bat` をダブルクリックし、録音ファイルを1つ選びます。ファイルを `Start.bat` にドロップしても起動できます。
2. コンソールに表示された保存先を開きます。実行ごとに `output` の下に新しいフォルダができます。
3. 各話者の WAV をいくつか試聴し、目的の人のフォルダを選びます。

**話者番号は録音ごとに変わります。** 保存対象の発話が最初に現れた人から順に `Speaker_01`、`Speaker_02` と番号を付けます。指定した人数より出力フォルダが少なくなることがあります。

## 環境構築（初回のみ）

Windows と Python 3.13 で動作確認しています。処理には CPU を使用します。以下のコマンドはプロジェクトフォルダで PowerShell を開いて実行してください。

### 1. Python 環境を用意する

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

### 2. 話者識別モデルを取得する

`models` は Git の管理対象外です。新しい環境ではインターネットに接続し、発話区間の検出と声の特徴抽出に使うモデルを取得します。既存の環境から `models` を丸ごとコピーした場合は、取得済みのモデルの準備を省略できます。

```powershell
New-Item -ItemType Directory -Force models
$base = 'https://github.com/k2-fsa/sherpa-onnx/releases/download'
curl.exe -fL "$base/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2" -o models/seg.tar.bz2
tar.exe -xf models/seg.tar.bz2 -C models
curl.exe -fL "$base/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx" -o models/embed.onnx
```

### 3. 文字起こしモデルを取得する

`Start.bat` はオフラインモードで起動するため、初回起動前に次のコマンドで Whisper の base モデルを取得します。常に `--no-text` を使う場合はこの手順を省略できます。

```powershell
Remove-Item Env:HF_HUB_OFFLINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8', download_root='models')"
```

## 起動コマンド

ファイル選択画面を開く場合

```powershell
.\Start.bat
```

3人の会話から2秒以上の発話だけを保存し、文字起こしを省略する場合

```powershell
.\Start.bat "D:\録音\会議.wav" --speakers 3 --minimum 2 --no-text
```

| 引数 | 初期値 | 指定内容 |
| --- | --- | --- |
| `file` | 選択画面を開く | 録音ファイル1件のパス。バッチはプロジェクトフォルダを基準に相対パスを解釈します |
| `--speakers` | `3` | 録音に登場する人数（正の整数） |
| `--minimum` | `1.0` | 保存する発話の最短秒数。小数も指定可能（例：`0.5`） |
| `--language` | `ja` | 文字起こしの言語コード（英語は `en`、中国語は `zh`） |
| `--no-text` | 指定なし | 指定すると WAV と CSV のみ保存 |

## 進捗と出力

話者識別は解析区間数、WAV 保存と文字起こしはファイル数を基準に、工程ごとの進捗率・経過時間・推定残り時間を表示します。音声やモデルの読み込み中は進捗率が表示されません。

```text
output/
└── 会議_20261214_093000_123456/
    ├── clips.csv
    ├── Speaker_01/
    │   ├── 00001.wav
    │   ├── 00001.txt
    │   ├── 00003.wav
    │   └── 00003.txt
    └── Speaker_02/
        ├── 00002.wav
        └── 00002.txt
```

- WAV は 48 kHz、モノラル、16 bit PCM です。ファイル番号は全話者を通した発話順です。
- 同じ番号の TXT に、その発話の文字起こしを UTF-8 で保存します。
- `clips.csv` に WAV の相対パスと元録音での開始秒・終了秒を記録します。切り出し位置を確認する際に使えます。

## 動作確認用サンプル（任意）

公開テスト音声（中国語・4人）を取得して実行できます。取得済みの場合は2行目だけ実行します。

```powershell
curl.exe -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/0-four-speakers-zh.wav -o models/test.wav
.\Start.bat models/test.wav --speakers 4 --language zh
```

## 注意点とトラブル対処

- 同時発話と判定した時間は除外します。重なった声を個別に分離する機能はありません。識別ミスや雑音が残る場合があるため、音声学習に使う前に試聴し、文字起こしも確認してください。
- 「指定した長さ以上の単独発話がありません」と表示されたら、人数を確認し、`--minimum 0.5` などで最短時間を短くして再実行してください。
- 文字起こしでモデルの読み込みに失敗した場合は、環境構築の手順3を再実行してください。先に保存された WAV と CSV はそのまま使えます。
- 録音全体をメモリに読み込みます。長時間の録音でメモリが不足する場合は、事前にファイルを分割してください。分割後はファイルごとに話者番号を確認してください。
