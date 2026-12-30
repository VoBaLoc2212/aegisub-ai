# Aegisub AI

Tạo bản nháp karaoke ASS từ một tệp audio hoặc video, nghe lại từng câu và sửa trong Aegisub. Nếu đã có bản timing thủ công, bạn có thể dùng chúng để học cách chia câu và căn mốc đầu, cuối câu cho bài mới.

[Hướng dẫn chi tiết](docs/USAGE.md) · [Kiến trúc hệ thống](docs/ARCHITECTURE.md) · [Dữ liệu và đánh giá](docs/DATA.md)

| Bạn đang có | Cách bắt đầu | Kết quả |
|---|---|---|
| Một bài hát hoặc video | Chạy `start.bat`, chọn tệp và bấm **Nhận diện và tạo timing** | Phụ đề `.ass` và mốc nhận diện `.words.json` |
| Audio gốc và ASS đã căn tay | Ghép cặp theo tên và chạy `train.bat` | `timing.profile.json` và `report.json` |
| Mốc từ đã xuất và ASS đã sửa | Chọn cả hai tệp trong mục **Huấn luyện** | Hồ sơ ngắt câu mới, không cần nhận diện lại |
| Muốn thử trước khi tải trọng số | Chọn **Thử với dữ liệu mẫu** trong giao diện | 8 câu mô phỏng, không có bản ghi âm |

## Cài đặt

### Windows

Dùng Python 3.12 64-bit có `venv` và `pip`. Mở PowerShell và chạy các lệnh sau nếu chưa có bản sao local.

```powershell
git clone https://github.com/VoBaLoc2212/aegisub-ai.git
cd aegisub-ai
.\start.bat
```

Nếu đã có thư mục dự án, nhấp đúp **start.bat** trong đó. Lần đầu ứng dụng cài thư viện vào `.venv`. Để cửa sổ lệnh mở, dùng trình duyệt tại địa chỉ `127.0.0.1` được in ra. Nhấn Ctrl+C để dừng sau khi tải các tệp cần giữ. Mô hình được tải ở lần nhận diện đầu tiên. Không cần API key.

### Linux và macOS

Dùng Python 3.12 trên nền tảng có các gói phụ thuộc tương thích.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Các lệnh `python` bên dưới chạy trong môi trường của dự án. Trên Windows, có thể thay `python` bằng `.\.venv\Scripts\python.exe`.

## Tạo phụ đề đầu tiên

1. Chọn đúng ngôn ngữ đang hát và track audio. Track đầu tiên là 0. Dùng **small** trên CPU làm cấu hình ban đầu.
2. Thử bản gốc trước. Khi nhạc lấn giọng, chọn **Tách giọng hát trước (UVR)**. Nghe lại cả hai kết quả trước khi chọn.
3. Chọn `\kf` để quét màu, `\k` để đổi màu hoặc chỉ lấy timing câu. Bấm vào từng dòng để nghe lại. Cột Actor ghi **CHECK** cho những dòng cần chú ý.
4. Tải cả hai tệp. Mở ASS với đúng bản ghi âm trong Aegisub. Lưu riêng các mốc từ gốc để lần sau chia lại câu hoặc huấn luyện.

Có thể chạy cùng quy trình bằng dòng lệnh. Chọn tên đầu ra mới nếu đã chạy trước đó.

```bash
python -m aegisub_ai time "song.mp4" --language vi --model small --tag kf -o outputs/song.ass
python -m aegisub_ai reflow outputs/song.words.json --gap 55 --chars 40 -o outputs/song-short.ass
```

## Huấn luyện từ audio và ASS thủ công

Đặt các bản sao trực tiếp trong hai thư mục sau. Tên trước phần mở rộng phải trùng nhau.

| Tập | Media | Mốc chuẩn |
|---|---|---|
| Học | `dataset/train/Mua.flac` | `dataset/train/Mua.ass` |
| Học | `dataset/train/Nang.mp4` | `dataset/train/Nang.ass` |
| Kiểm tra | `dataset/test/Gio.mp3` | `dataset/test/Gio.ass` |

Giữ riêng các bài kiểm tra, kể cả các bản mã hóa khác của cùng bản thu. Dùng đúng bản audio còn nguyên đoạn dạo. Tệp chỉ có lời chính có thể bỏ `--style Lyrics`. Nếu có cả bản dịch, thay `Lyrics` bằng tên Style lời gốc, ví dụ `Romaji`.

```bash
python -m aegisub_ai audit dataset/train --style Lyrics
python -m aegisub_ai audit dataset/test --style Lyrics
python train_batch.py --language vi --style Lyrics --model small
```

- **Kiểm tra đầu vào** bằng `audit` trước khi tải mô hình. Lệnh này chỉ đọc, kiểm tra tên cặp, tệp rỗng, cấu trúc ASS, Style và chồng dòng. Nó chưa xác minh hai tệp cùng bản thu.
- **Huấn luyện** bằng lệnh cuối hoặc chạy `train.bat`. Chương trình lưu nhận diện theo nội dung media và cấu hình. Nếu chỉ sửa ASS, lần sau có thể dùng lại mốc từ.
- **Đánh giá** trong `outputs/run-…/report.json`. Đọc danh sách `skipped` trước khi so sánh F1 của quy tắc mặc định với F1 của hồ sơ mới. Mỗi câu chỉ được tính đúng khi cả hai đầu lệch không quá 250 ms. Không có bài test hợp lệ thì chưa có điểm.
- **Sử dụng** bằng cách mở **Tùy chỉnh ngắt câu** trong giao diện, chọn `timing.profile.json` từ thư mục lần chạy rồi nhận diện bài mới.

## Hệ thống hoạt động thế nào?

```mermaid
flowchart TD
    A["Audio hoặc video"] --> B["FFmpeg và UVR tùy chọn"]
    B --> C["Whisper tạo mốc từ"]
    C --> D["Chia câu và căn thời gian"]
    D --> E["ASS karaoke"]
    E --> F["Chỉnh tay trong Aegisub"]
    F --> G["Học từ mốc chuẩn"]
    C --> G
    G --> H["Hồ sơ cá nhân"]
    H --> D
```

Phần học riêng là hồi quy logistic cho vị trí ngắt câu và độ dịch trung vị cho đầu, cuối câu. Whisper cung cấp thời gian từng từ. Phiên bản này chưa huấn luyện lại Whisper hoặc học trực tiếp từng âm tiết từ thẻ `\k`. Hát luyến, bè, rap nhanh và khoảng nhạc không lời có thể gây nhận sai. Hãy rà lại cả những dòng không có CHECK.

## Phát triển và kiểm thử

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m aegisub_ai train examples -o outputs/demo.profile.json
python -m aegisub_ai reflow examples/demo.words.json --profile outputs/demo.profile.json -o outputs/demo.ass
```

Bộ kiểm thử dùng dữ liệu minh họa, âm thanh im lặng và mô phỏng phản hồi nhận diện. Không cần tải trọng số hoặc sử dụng dữ liệu cá nhân. [Quy trình CI](.github/workflows/tests.yml) chạy trên Ubuntu và Windows. Điểm đo trên chính dữ liệu mẫu không cho biết chất lượng trên bài hát mới.

**Quyền riêng tư.** Máy chủ giao diện chỉ lắng nghe trên máy cá nhân. Không công khai cổng này. Dữ liệu trong `dataset/`, `models/`, `outputs/` và môi trường Python được bỏ qua khi thêm tệp vào Git. Trước khi commit hãy xem `git diff --cached --name-only`. Cache, báo cáo và bản ghi mốc từ có thể chứa thông tin riêng. Trọng số của bên thứ ba được tải riêng. Xem [nguồn và xử lý lỗi](docs/USAGE.md).
