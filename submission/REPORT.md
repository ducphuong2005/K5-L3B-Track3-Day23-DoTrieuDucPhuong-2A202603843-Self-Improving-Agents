# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Dev và lượt đề xuất chạy ở mode `mock` với định danh model `qwen/qwen3-coder-30b-a3b-instruct`. |
| Lý do chọn ngưỡng trước val | Giữ ngưỡng mẫu đã công bố trước khi tạo ứng viên. Trên 40 cặp, yêu cầu tăng ròng ít nhất 4 bài (+10 điểm phần trăm) và tối đa 2 hồi quy. Chặn mọi hồi quy trên bài protected và mọi lỗi nghiêm trọng. Giới hạn tăng token ở 20% để kiểm soát chi phí. Báo p và khoảng tin cậy 90% để thể hiện độ bất định của mẫu, dùng các ngưỡng vận hành để quyết định và yêu cầu smoke đạt 3/3 khi đổi phiên bản. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Ứng viên được sinh bằng `run.py propose` từ `submission/idea.json`, với `used_example=false` và `edited_by_human=false`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Cấu hình khóa, ứng viên và cụm dev | _(điền)_ |
| Dự đoán, bảng ghép cặp và thống kê | _(điền)_ |
| Token, quyết định và rollback | _(điền)_ |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu hướng dẫn cho `chunk` dựa trên `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0` và `dev-chunk-f227677edf`. Cả ba `issue.md` yêu cầu từ chối đầu vào rỗng và kích thước lô không dương, đồng thời giữ lô cuối chưa đủ kích thước. Cả ba trace đều qua test công khai và trượt với nhãn `edge_empty`. Dự đoán +7,5 điểm phần trăm tương ứng kịch bản sửa ròng 3 trên 40 bài. Dự đoán +6,5% token dựa trên độ dài câu thêm so với trung bình khoảng 460 token mỗi bài dev của v0. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | _(điền)_ |
| Δpass và Δtoken: dự đoán so với đo thật | _(điền)_ |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | _(điền)_ |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | _(điền)_ |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | _(điền)_ |
| Bước tiếp theo và cách kiểm chứng | _(điền)_ |
