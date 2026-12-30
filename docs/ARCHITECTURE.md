# Kiến trúc Aegisub AI

[README](../README.md) · [Dữ liệu và đánh giá](DATA.md)

## Phạm vi triển khai

Ứng dụng chạy trên một máy. Giao diện trong trình duyệt gọi FastAPI trên cổng ngẫu nhiên của 127.0.0.1. CLI và chương trình huấn luyện gọi thẳng các mô-đun Python. Tệp JSON là điểm trao đổi dữ liệu giữa các lần chạy. Không cần cơ sở dữ liệu hay dịch vụ nhận diện bên ngoài. Kết nối mạng được dùng khi cài phụ thuộc và lấy mô hình chưa có sẵn.

```mermaid
flowchart TD
    UI["index.html"] --> API["app.py · FastAPI"]
    CLI["python -m aegisub_ai"] --> P["pipeline.py"]
    API --> P
    API --> ASR["recognize.py"]
    CLI --> ASR
    ASR --> UVR["vocals.py · tùy chọn"]
    ASR --> W["Mốc từ"]
    W --> P
    P --> T["timing.py"]
    P --> A["ass.py"]
    T --> L["Câu đã căn"]
    L --> A
    A --> S["Phụ đề ASS"]
```

## Trách nhiệm của từng phần

| Mô-đun | Nhận và trả về | Trách nhiệm |
|---|---|---|
| [app.py](../app.py) và [index.html](../index.html) | Tệp người dùng, cấu hình, bản xem trước | Phục vụ trang, giới hạn host, kiểm tra token phiên, quản lý tệp tạm và tải kết quả |
| [__main__.py](../aegisub_ai/__main__.py) | Tham số CLI và đường dẫn | Điều phối time, reflow, train, eval, audit. Từ chối ghi đè đầu ra CLI |
| [pipeline.py](../aegisub_ai/pipeline.py) | Mốc từ, cấu hình, hồ sơ → danh sách câu và ASS | Dùng chung cho web và CLI. Ưu tiên thư mục mô hình cục bộ nếu tồn tại |
| [recognize.py](../aegisub_ai/recognize.py) | Media → dữ liệu từ | Chọn track bằng FFmpeg, giữ độ trễ đầu track, trích RMS, gọi faster-whisper theo từng từ |
| [vocals.py](../aegisub_ai/vocals.py) | Stereo 44,1 kHz → mono 16 kHz | Kiểm tra trọng số UVR, tách giọng theo khối 45 giây với ngữ cảnh 2 giây, cắt phần đệm |
| [timing.py](../aegisub_ai/timing.py) | Từ → nhóm câu | Kiểm tra thứ tự, tính đặc trưng, chọn vị trí ngắt và giới hạn dịch mốc |
| [ass.py](../aegisub_ai/ass.py) | ASS ↔ mốc chuẩn hoặc câu | Lọc Style, kiểm tra thời lượng, xuất Unicode, bảo vệ ký tự điều khiển và tạo thẻ karaoke |
| [learn.py](../aegisub_ai/learn.py) | Từ và ASS → hồ sơ hoặc chỉ số | Gán nhãn, học trọng số, đo F1 trên tập độc lập |
| [train_batch.py](../train_batch.py) và [batch.py](../aegisub_ai/batch.py) | Thư mục cặp tệp → báo cáo, cache, hồ sơ | Tách giao diện dòng lệnh khỏi duyệt dữ liệu, khử trùng và điều phối huấn luyện |

## Một lần nhận diện

```mermaid
sequenceDiagram
    participant U as Trình duyệt
    participant S as FastAPI
    participant R as Nhận diện
    participant P as Chia câu và xuất ASS
    U->>S: POST /read với media và cấu hình
    S->>R: Ghi bản tạm, chọn track và mô hình
    R-->>S: Mốc từ theo đơn vị 10 ms
    S-->>U: JSON sau khi dọn thư mục tạm
    U->>S: POST /export với mốc từ và hồ sơ
    S->>P: Kiểm tra, chia câu và tạo thẻ
    P-->>U: Danh sách dòng và nội dung ASS qua API
    Note over U,S: Đổi ngưỡng ngắt hoặc kiểu karaoke chỉ gọi lại /export
```

Mỗi tiến trình web giữ một mô hình Whisper gần nhất và một khóa cho bước nhận diện. Các yêu cầu nhận diện cùng tiến trình chờ nhau. CLI và batch là tiến trình độc lập nên có thể cạnh tranh RAM hoặc VRAM nếu chạy song song. Toàn bộ PCM được giải mã trong bộ nhớ. Với video dài, nên thử một đoạn ngắn trước khi chạy cả tệp.

| Giao diện HTTP | Dữ liệu | Kết quả |
|---|---|---|
| GET / | Không có | HTML chứa token của tiến trình |
| GET /demo | Không có | Dữ liệu minh họa |
| POST /read | multipart, media, language, size, device, vocals, track, prompt | `aegisub-words-1` |
| POST /export | JSON, data, model tùy chọn, tag, gap, chars | `lines` và `ass` |
| POST /train | multipart, danh sách files gồm các cặp words.json và ASS | `aegisub-break-1` |

Mọi POST cần header `X-Aegisub`. Trình duyệt tự gắn header. Host hoặc token sai trả 403, dữ liệu không qua kiểm tra kiểu của FastAPI trả 422. Lỗi xử lý được middleware chuyển thành 400 kèm trường error. API dành cho ứng dụng cục bộ, chưa có xác thực nhiều người dùng.

## Huấn luyện và tái sử dụng

```mermaid
flowchart TD
    D["dataset/train hoặc dataset/test"] --> V{"Cặp hợp lệ?"}
    V -->|Không| S["report.json · skipped"]
    V -->|Có| C{"Đã có cache?"}
    C -->|Chưa| R["Whisper"]
    R --> W["Mốc từ"]
    C -->|Có| W
    W --> T{"Tập nào?"}
    T -->|train| L["Gán nhãn và học"]
    L --> P["timing.profile.json"]
    T -->|test| E["Đánh giá mặc định và sau học"]
    P --> E
    E --> B["report.json · evaluation"]
```

Mỗi lần chạy có thư mục riêng. Cache dùng SHA-256 của media, cấu hình nhận diện và phiên bản định dạng cache. Đổi phụ đề không làm mất cache âm thanh. Thay trọng số tại cùng đường dẫn cần làm mới cache. Nếu hai tệp media giống từng byte, bản đã dùng trước được ưu tiên. Bản thu lại hoặc mã hóa khác vẫn phải tách thủ công. Khi một bài lỗi, chương trình ghi lý do và tiếp tục với các cặp khác. Nếu tập học không đủ nhãn, chương trình ghi lỗi và không xuất hồ sơ mới.

## Khi mở rộng

- Thay bộ nhận diện bằng cách trả đúng hợp đồng mốc từ. Cập nhật khóa cache nếu cách tạo mốc thay đổi.
- Khi đổi số lượng hoặc thứ tự đặc trưng, tăng phiên bản định dạng hồ sơ và thêm kiểm thử tương thích. Đọc trọng số cũ theo thứ tự mới có thể làm sai điểm chia câu.
- Nếu phát triển bộ căn âm tiết từ thẻ karaoke, cần lưu nhãn từng âm tiết, căn văn bản với phần hát và đo sai số mốc riêng. F1 của câu hiện tại không đo được độ chính xác này.
