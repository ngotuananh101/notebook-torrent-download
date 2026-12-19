# Ponta Upload

Chạy trên Jupyter Linux có Internet và cho phép BitTorrent, tunnel. Không cần GPU. Chỉ chia sẻ nội dung có quyền sử dụng. Với Kaggle hoặc Colab, kiểm tra điều khoản và giới hạn mạng trước khi dùng.

## Khởi động

1. Import `ponta-upload.ipynb`. Đặt Secrets trong Kaggle, Colab hoặc biến môi trường trước khi chạy.
2. Cần `ABYSS_API_KEY`. Nếu thiếu, ô 2 hỏi bằng getpass. Mỗi lần chạy ô 4, notebook tự sinh và in `UI_TOKEN` mới. Dán token vào trang đăng nhập. Token cũ hết hiệu lực khi server cũ dừng. Không cần Secret cho UI. Xóa output trước khi chia sẻ notebook.
3. Chạy các ô từ trên xuống. Mở URL ở ô 4, đăng nhập, dán magnet. Sau khi hoàn tất có thể mở hoặc sao chép link Abyss. Dùng nút Hủy trước khi dừng máy để cho phép dọn dữ liệu. Lệnh `stop_ponta()` dừng server và tunnel.

## Git

Đưa nội dung thư mục này lên thư mục gốc của repo public. Có thể chỉ đưa thư mục ui với index.html, style.css và app.js. Không cần npm. Đặt trong ô 1

```python
UI_REPO = "https://github.com/USERNAME/ponta-upload.git"
UI_REF = "main"
```

Chạy lại ô 3 và 4 khi hàng đợi đã trống. Nên ghim SHA của commit tin cậy vì JavaScript nhận UI token. Để trống UI_REPO để dùng bản tích hợp. Lỗi Git sẽ dừng ô 3. Backend chạy từ bản nhúng. Nếu sửa server.py hoặc muốn làm mới bản nhúng, chạy `python bundle.py` ở gốc dự án trước khi import lại notebook.

## Cloudflare

Mặc định Quick Tunnel tạo URL tạm. Với tên miền riêng, ánh xạ hostname của tunnel tới http://127.0.0.1:18080, gán Secret CF_TUNNEL_TOKEN và đặt PUBLIC_URL thành URL HTTPS tương ứng. Dùng thêm Cloudflare Access cho tên miền riêng. TUNNEL=False chỉ mở loopback. Video đi thẳng từ máy chạy notebook đến Abyss. Tunnel phục vụ trang quản lý và API.

## Nơi lưu video
Server tự chọn khi chạy ô 4. Kaggle dùng `/kaggle/temp/ponta-upload/downloads`, Colab dùng `/content/ponta-upload/downloads`, môi trường khác dùng `ponta-upload/downloads` bên trong thư mục tạm hệ thống. Nếu không ghi được, server báo lỗi. Ô 4 và UI hiển thị đường dẫn cùng dung lượng trống của phân vùng này. Dung lượng khả dụng phụ thuộc phiên và hạn mức của nền tảng.

## Giới hạn

- Một tác vụ mỗi lần, tối đa 10 tác vụ chưa xong, giữ 100 mục trong RAM. Hủy upload có thể chậm khi đang chờ mạng. Khi đã gửi đủ dữ liệu, kiểm tra Abyss trước khi gửi lại để tránh trùng.
- Ưu tiên DHT, chỉ giữ tracker UDP trong danh sách trusted ở server.py. Loại web seed, nguồn trực tiếp và tracker khác trong magnet. Torrent riêng tư hoặc mạng chặn P2P có thể không hoạt động. Quá 3 phút chờ metadata hoặc 10 phút không tiến triển thì báo lỗi.
- Mỗi tác vụ có thư mục tạm riêng. Xóa cả khi lỗi hoặc hủy. Dừng cưỡng bức có thể để lại thư mục ponta-* trong thư mục tải. Kiểm tra trước khi xóa. Phiên mới không khôi phục tác vụ cũ.
- Không đưa khóa, token, mật khẩu hoặc output đang chạy lên Git.
