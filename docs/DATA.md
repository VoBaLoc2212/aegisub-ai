# Dữ liệu và đánh giá

[README](../README.md) · [Kiến trúc](ARCHITECTURE.md)

## Chuẩn bị nhãn

Chép bản sao media và ASS v4+ UTF-8 vào cùng một tập. Một tên chỉ ứng với một tệp media và một phụ đề. Bộ ghép bỏ qua hoa thường và không duyệt thư mục con. Chọn một Style duy nhất cho dòng hát chính nếu có bản dịch hoặc hiệu ứng chồng lên nhau. Các dòng Comment bị bỏ qua. Tệp ASS được đọc theo thứ tự trường chuẩn của Aegisub.

```bash
python -m aegisub_ai audit dataset/train --style Romaji
python -m aegisub_ai audit dataset/test --style Romaji
```

Mỗi lần chạy trả `ready` (số cặp hợp lệ về cấu trúc), `lines` (tổng câu được chọn) và `issues`. Mã thoát 0 nếu có cặp và không lỗi, 1 nếu rỗng hoặc có lỗi. Hãy nghe đối chiếu đoạn đầu và cuối bài vì tệp cùng tên vẫn có thể lệch intro hoặc khác tốc độ. Không chia ngẫu nhiên các câu của cùng một bài sang hai tập.

## Mốc từ

Mọi thời gian nội bộ là số nguyên theo đơn vị 10 ms. Khoảng thời gian tính từ đầu đến ngay trước cuối. Ví dụ một mốc từ với phần bắt đầu tại 1 giây và kết thúc tại 1,29 giây.

```json
{
  "format": "aegisub-words-1",
  "language": "vi",
  "duration": 240,
  "words": [
    {"text": " Mưa", "start": 100, "end": 129, "segment": 0, "prob": 0.92, "plain": false, "dip": 0.25}
  ]
}
```

| Trường | Ý nghĩa |
|---|---|
| duration | Tổng độ dài audio theo đơn vị 10 ms |
| text | Chữ nhận diện, có thể chứa khoảng trắng đầu từ để ghép văn bản |
| start, end | Mốc tuyệt đối, không âm, không chồng, end lớn hơn start và không vượt duration |
| segment | Số thứ tự đoạn Whisper |
| prob | Điểm tin cậy nhận diện trong khoảng 0 đến 1 |
| dip | Độ trũng năng lượng tại cuối từ so với vùng lân cận, từ 0 đến 1 |
| plain | true khi chỉ có mốc cả đoạn, không tạo karaoke giả cho từng từ |

Ví dụ đầy đủ trong [demo.words.json](../examples/demo.words.json). Khi tạo ASS, khoảng nghỉ dùng thẻ thời lượng trống. Tổng thời lượng các thẻ phải bằng thời lượng dòng. CHECK gợi ý dòng thiếu mốc từ, có điểm dưới 0,42, từ dài hơn 2 giây hoặc một đơn vị nhận diện chứa nhiều từ.

## Hồ sơ ngắt câu

Mỗi từ được gán vào dòng chứa trung điểm của nó. Chỉ các cặp từ có nhãn cùng dòng hoặc hai dòng liên tiếp được dùng học. Từ thiếu mốc riêng không dùng làm nhãn. Với tập học, bỏ bài nếu dưới 60% dòng có từ khớp hoặc hơn một nửa số từ không gán được. Quy tắc này không loại các bài test chỉ vì nhận diện kém.

Mô hình hồi quy logistic dùng 10 đặc trưng theo thứ tự trong [features](../aegisub_ai/timing.py). Các đặc trưng gồm khoảng nghỉ chuẩn hóa, cờ nghỉ từ 200 ms, đổi đoạn, hai loại dấu câu, độ trũng âm lượng, hai thời lượng từ, chữ hoa đầu từ sau và điểm tin cậy thấp hơn. Phần tử thứ 11 là hệ số chặn. Cần ít nhất 3 vị trí ngắt và 5 cặp cùng dòng để chạy. Mức tối thiểu kỹ thuật này không đảm bảo khả năng áp dụng sang bài khác.

| Trường trong [hồ sơ mẫu](../examples/demo.profile.json) | Cách dùng |
|---|---|
| format | `aegisub-break-1` |
| weights | 10 trọng số và 1 hệ số chặn |
| head | Trung vị độ dịch đầu dòng, giới hạn −350 đến +200 ms |
| tail | Trung vị độ dịch cuối dòng, giới hạn −200 đến +350 ms |
| stats | Số cặp tệp, số dòng có nhãn, số điểm ngắt và số vị trí đã xét |

Thuật toán quy hoạch động chọn các ranh giới trên toàn chuỗi. Mặc định buộc ngắt khi nghỉ từ 650 ms, ưu tiên dòng không quá 44 ký tự và 7 giây. Một đơn vị riêng quá dài được giữ nguyên. Khi dịch đầu và cuối, ranh giới bị giới hạn bởi khoảng trống với câu lân cận.

## Đọc báo cáo

Kiểm tra `files`, `skipped`, `stats` và `evaluation` trong `outputs/run-…/report.json`. Nếu không có tập test hợp lệ, evaluation là null. Mỗi câu dự đoán chỉ ghép với tối đa một câu chuẩn theo thứ tự thời gian. Hai mốc đầu và cuối đều phải lệch không quá 250 ms.

**F1 = 2 × số câu khớp / (số câu chuẩn + số câu dự đoán).** Ví dụ giả định 80 câu khớp trong 100 câu chuẩn và 90 câu dự đoán cho F1 bằng 0,8421. So sánh default và trained trên cùng tập. Nếu chỉ chuyển vài ranh giới tốt hơn nhưng làm sai nhiều câu khác, tiếp tục dùng cấu hình mặc định và rà nhãn trước khi học lại.

Để đánh giá độc lập với dữ liệu đã nhận diện, đặt các cặp `.words.json` và `.ass` vào một thư mục riêng rồi chạy `python -m aegisub_ai eval <thư-mục> --profile <tệp-hồ-sơ>`. Điểm F1 không đo lỗi chính tả, chất lượng tách giọng hay mốc từng âm tiết.
