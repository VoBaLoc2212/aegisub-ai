# Hướng dẫn sử dụng

[README](../README.md) · [Kiến trúc](ARCHITECTURE.md) · [Quy cách dữ liệu](DATA.md)

Ứng dụng chạy trên máy cá nhân. Chọn audio hoặc video, nhận diện lời hát, nghe lại từng câu và xuất phụ đề ASS. Khi có thời điểm từng từ, ứng dụng tạo sẵn thẻ karaoke. Bạn hoàn thiện bản nháp trong Aegisub rồi có thể dùng chính bản đã chỉnh để dạy mô hình ngắt câu.

## Đã có audio và phụ đề thủ công

Trên Windows, cài Python 3.12 64-bit rồi giải nén cả gói. Có thể chạy **train.bat** ngay. Bạn không phải tạo phụ đề tự động trước.

1. Chép từng cặp vào **dataset/train**. Ví dụ `Mua.mp3` và `Mua.ass`, `Nang.wav` và `Nang.ass`. Mỗi tên chỉ có một tệp âm thanh hoặc video và một ASS. Đặt trực tiếp trong thư mục, không để trong thư mục con. Dùng đúng bản thu đã timing, kể cả phần mở đầu. Giữ tệp gốc của bạn ở nơi riêng.
2. Nếu có đủ bài, để riêng các bài khác trong **dataset/test** để kiểm tra. Đừng dùng hai bản mã hóa hoặc hai đoạn của cùng bài ở hai tập. Công cụ chỉ phát hiện được bản sao giống hệt từng byte.
3. Nhấp **train.bat**. Chọn ngôn ngữ hát, chẳng hạn `vi`, `ja`, `en` hoặc `auto`. Nếu tệp ASS chỉ có lời chính, nhấn Enter ở câu hỏi Style. Nếu có cả bản dịch, nhập đúng tên Style lời chính trong Aegisub, ví dụ `Romaji`. Tên này áp dụng cho cả hai tập. Nếu mỗi bài có Style khác nhau, hãy chuẩn hóa trên bản sao. Khi hai ngôn ngữ dùng cùng Style, cần lọc riêng lời chính trước. Các dòng Dialogue được chọn không được chồng nhau. Dòng Comment được bỏ qua.
4. Chọn `y` nếu cần tách giọng. Nhấn Enter để giữ bản phối gốc. Mặc định dùng Whisper small trên CPU. Lần đầu cần Internet. Mỗi lần chạy đọc lại các mốc ASS và học từ tất cả cặp hợp lệ trong tập train. Nếu chỉ sửa mốc ASS, chương trình dùng lại kết quả nhận diện trong `outputs/cache`. Xóa cache nếu thay trọng số cục bộ mà vẫn giữ tên mô hình. Cache chứa lời nhận diện, hãy giữ riêng tư.
5. Xem thư mục **outputs/run-…** mới nhất. Tệp **report.json** ghi các bài được dùng, bài bị bỏ qua và lý do. Nếu đủ dữ liệu, thư mục này có **timing.profile.json**. Không có tập test thì không có điểm đánh giá. Nếu có, so sánh F1 trước và sau học trên cùng những bài được ghi trong báo cáo. Nếu F1 giảm, hãy giữ cách chia mặc định và kiểm tra các bản timing.
6. Chạy **start.bat**, mở **Tùy chỉnh ngắt câu** và chọn **timing.profile.json**. Với bài mới, dùng cấu hình nhận diện tương tự khi học. Tệp ASS gốc không bị thay đổi.

Công cụ học cách chia câu và căn đầu, cuối câu. Mốc từng từ do Whisper ước lượng. Các thẻ karaoke có sẵn trong ASS không được dùng để dạy bộ căn âm tiết. Lời gốc cũng không được dùng để sửa bộ nhận diện. Chỉ số báo cáo đo ranh giới câu.

Nếu dùng dòng lệnh, sau khi cài thư viện, có thể chạy từ thư mục dự án. Bỏ `--style` nếu đã lọc ASS. Thay `--language`, `--model`, `--track`, `--device` theo nhu cầu. Thêm `--vocals` để tách giọng.

```bash
python train_batch.py --language vi --style Lyrics --model small --track 0 --device cpu
```

## Chạy trên Windows

1. Giải nén toàn bộ ZIP vào thư mục bạn có quyền ghi, chẳng hạn `D:\Aegisub-AI`. Không chạy ngay từ trong ZIP.
2. Cài [Python 3.12 64-bit](https://www.python.org/downloads/windows/) cùng Python Launcher hoặc chọn **Add Python to PATH** khi cài.
3. Nhấp đúp **start.bat**. Lần đầu chương trình tạo môi trường riêng và tải các thư viện. Trình duyệt sẽ mở địa chỉ nội bộ. Nếu không tự mở, sao chép địa chỉ bắt đầu bằng `http://127.0.0.1` từ cửa sổ dòng lệnh.
4. Giữ cửa sổ dòng lệnh mở trong lúc làm việc. Để dừng, bấm Ctrl+C trong cửa sổ đó. Lưu các tệp cần giữ trước khi đóng hoặc tải lại trang.

**Thử nhanh** bằng nút **Thử với dữ liệu mẫu**. Mẫu gồm 8 câu minh họa với mốc thời gian tạo sẵn, không kèm âm thanh. Mở `examples/karaoke.ass` trong Aegisub để kiểm tra định dạng.

Trên Linux hoặc macOS có Python 3.12, chạy từ thư mục dự án.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

## Tạo timing cho bài đầu tiên

1. Kéo tệp vào ô nguồn. Có thể dùng MP3, WAV, FLAC, M4A, MP4, MKV hoặc định dạng khác mà FFmpeg trên máy giải mã được. Với video nhiều bản âm thanh, chọn số thứ tự track ở mục **Thiết bị và gợi ý nhận diện**. Track đầu tiên là 0.
2. Chọn ngôn ngữ đang hát. Bắt đầu với **small** và **CPU**. Dùng **tiny** để thử nhanh. Nếu chọn NVIDIA CUDA, máy cần trình điều khiển và thư viện GPU tương thích với CTranslate2.
3. Chọn **Âm thanh gốc** trước. Nếu nhạc nền lấn giọng, thử **Tách giọng hát trước (UVR)**. Bước này chạy trên CPU và mất thêm thời gian. Phần nghe lại luôn phát bản gốc. Từ khóa gợi ý chỉ hỗ trợ nhận diện, không phải lời bài hát dùng để ép khớp thời gian.
4. Chọn **Quét màu từng từ** (\kf), **Đổi màu từng từ** (\k) hoặc **Chỉ căn từng câu**. Bấm **Nhận diện và tạo timing**. Lần đầu dùng mỗi mô hình cần Internet để tải trọng số. Không cần khóa API.
5. Bấm từng dòng để nghe lại. Đoạn màu cam và nhãn **CHECK** gợi ý chỗ cần kiểm tra. Khung xem trước đánh dấu từ khi đến mốc bắt đầu. Hiệu ứng quét của ASS hiển thị trong Aegisub hoặc trình phát có hỗ trợ libass.
6. Có thể đổi kiểu karaoke, giới hạn số ký tự, khoảng nghỉ và mô hình ngắt câu mà không chạy lại Whisper. Mặc định khoảng nghỉ từ 650 ms bắt buộc xuống câu. Các giới hạn 44 ký tự và 7 giây không cắt đôi một từ hoặc một đoạn thiếu mốc từ.
7. Tải **cả hai** tệp. Mở `.ass` trong Aegisub, sau đó mở đúng video hoặc audio gốc. Kiểm tra cột Actor, các mốc hát kéo dài, đoạn dạo và phần điệp khúc. Bản `.words.json` giữ các mốc nhận diện gốc để huấn luyện, không cần mở trong Aegisub.

## Huấn luyện từ những bản đã chỉnh

Ví dụ sau khi tải hai tệp `mua.ass` và `mua.words.json`, hãy giữ một bản sao phụ đề gốc. Trong Aegisub, chỉnh bản `mua.ass` cho đúng rồi lưu lại dạng ASS UTF-8. Nếu trình duyệt tự thêm số vào tên tải xuống, đổi tên để tiền tố của hai tệp trùng nhau.

- Chỉ giữ một dòng lời chính tại mỗi thời điểm. Xóa bản dịch, dòng hiệu ứng và các lớp hát đồng thời khỏi **bản dùng để học**. Các dòng Comment được bỏ qua. Dùng đúng phiên bản audio đã nhận diện.
- Trong mục **Huấn luyện**, chọn cùng lúc các cặp `.words.json` và `.ass`, rồi bấm **Huấn luyện**. Có thể thử trước bằng đúng hai tệp `examples/demo.words.json` và `examples/demo.ass`.
- Dùng **Áp dụng ngay** để xem thay đổi. Bấm **Tải mô hình** để lưu. Những lần sau chọn tệp `.profile.json` ở **Tùy chỉnh ngắt câu**. Mỗi lần huấn luyện dùng toàn bộ các cặp bạn chọn lúc đó. Muốn giữ bài cũ, hãy chọn cả các cặp cũ.
- Tập thật nên có nhiều bài và nhiều kiểu câu. Chừa riêng một vài bài chưa học để đo chất lượng. Không dùng hồ sơ minh họa như một mô hình đã học cách hát thực tế.

### Mô hình học gì?

Whisper nhận diện từ và ước lượng thời gian. Phần học riêng dùng trung điểm từng từ để đối chiếu với dòng ASS đã sửa. Mỗi cặp từ liền kề có nhãn **ngắt câu** hoặc **cùng câu**. Hồi quy logistic có điều chuẩn học từ khoảng nghỉ, thời lượng từ, dấu câu, độ trũng âm lượng, độ tin cậy và ranh giới đoạn Whisper. Mô hình còn học trung vị độ dịch đầu và cuối câu. Bộ chia câu dùng quy hoạch động, giới hạn thời lượng và tránh chồng dòng. Khi chưa có hồ sơ, ứng dụng dùng quy tắc mặc định.

Cần tối thiểu 3 chỗ ngắt và 5 cặp cùng câu để chạy thử. Đây chỉ là kiểm tra kỹ thuật. Với dữ liệu lệch quá nhiều, bộ học báo lỗi. Chữ sửa trong ASS và các thẻ karaoke chỉnh tay không cập nhật trọng số Whisper hay huấn luyện lại mốc từng từ.

## Dòng lệnh

Mở terminal ở thư mục dự án sau khi cài thư viện. Trên Windows có thể thay `python` bằng `.venv\Scripts\python.exe`. Hãy dùng tên đầu ra mới để tránh ghi đè.

```bash
python -m aegisub_ai time "bai-hat.mp4" -o outputs/bai-hat.ass --language vi --model small --tag kf
python -m aegisub_ai time "ban-phoi.wav" -o outputs/tach-giong.ass --language vi --vocals
python -m aegisub_ai train examples -o outputs/thu.profile.json
python -m aegisub_ai reflow examples/demo.words.json --profile outputs/thu.profile.json -o outputs/thu.ass
```

Với dữ liệu riêng, đặt các cặp cùng tên vào hai thư mục riêng biệt. Tất cả tệp phải nằm trực tiếp trong từng thư mục.

```bash
python -m aegisub_ai train training/train -o outputs/ca-nhan.profile.json
python -m aegisub_ai eval training/test
python -m aegisub_ai eval training/test --profile outputs/ca-nhan.profile.json
python -m aegisub_ai time "bai-moi.mp3" --profile outputs/ca-nhan.profile.json -o outputs/bai-moi.ass
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Lệnh eval so sánh số dòng khớp một đối một với bản chuẩn. Cả điểm đầu và điểm cuối phải nằm trong sai số 250 ms. Chỉ số F1 đánh giá mốc câu, không đánh giá lời hay độ chính xác karaoke từng từ. Tham số CLI `--gap` tính theo phần trăm giây, ví dụ 65 tương ứng 650 ms.

## Giới hạn và xử lý sự cố

- Ứng dụng tạo tệp độc lập để mở trong Aegisub. Không tự điều khiển cửa sổ Aegisub. Thẻ karaoke dùng đơn vị 0,01 giây. Khoảng nghỉ được giữ bằng thẻ thời lượng rỗng. Dòng thiếu mốc từ dùng timing cả câu và đánh dấu CHECK.
- Whisper có thể bỏ sót hoặc đoán sai khi hát luyến, rap nhanh, hát bè, nhạc nền lớn hay đoạn không lời. Đơn vị nhận diện có thể gồm nhiều âm tiết, nhất là với tiếng Nhật, Hàn hoặc Trung. CHECK không bắt được mọi lỗi. Chế độ này không xác định các đoạn nhạc không lời và cũng có thể nhận cả hội thoại.
- Không phát được bản xem trước thì kiểm tra kết quả ASS trong Aegisub. Trình duyệt có thể không hỗ trợ codec mà FFmpeg vẫn đọc được. Không có audio hoặc chọn sai track sẽ báo lỗi. Tệp dài cần nhiều RAM và dung lượng tạm vì chương trình giải mã toàn bộ âm thanh.
- Khi lỗi GPU hãy thử CPU. Nếu tải mô hình bị gián đoạn, kiểm tra mạng. Có thể đặt bản CTranslate2 đã tải đầy đủ ở `models/small/` rồi chọn small trên giao diện. Tương tự cho các kích thước khác. Với CLI có thể truyền đường dẫn thư mục vào `--model`.
- Tệp nguồn được xử lý qua máy chủ nội bộ trên 127.0.0.1. Ứng dụng dùng bản tạm trong khi nhận diện, không gửi nội dung bài hát đến dịch vụ nhận diện bên ngoài. Mô hình Whisper tải từ Hugging Face. UVR tải một lần từ GitHub vào `models/` và kiểm tra SHA-256 trước khi dùng. Không mở máy chủ này ra Internet.
- Khi thử nghiệm dự án đã chạy nhận diện CPU trên FLAC và MP4 chứa giọng nói, thử chế độ tách giọng và kiểm tra hiển thị ASS bằng libass. Mẫu tiếng Việt trong examples là dữ liệu mô phỏng. Chưa đo độ chính xác trên tập giọng hát thật.

## Tài liệu kỹ thuật

- [faster-whisper và word timestamps](https://github.com/SYSTRAN/faster-whisper#word-level-timestamps)
- [Thẻ karaoke của Aegisub](https://aegisub.org/docs/latest/ass_tags/#karaoke-effect)
- [Tách giọng bằng sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/source-separation/models.html) và [trọng số UVR](https://github.com/k2-fsa/sherpa-onnx/releases/tag/source-separation-models)

Gói mã nguồn không chứa trọng số của bên thứ ba. Kiểm tra giấy phép tương ứng khi phân phối lại mô hình.
