# Chạy Backend và AI Service trên Windows 11

Hướng dẫn này dành cho máy Windows 11 64-bit, ví dụ Dell G15 i7-13650HX, RAM 24 GB, RTX 4050 Laptop 6 GB VRAM. Chạy **PowerShell**; mỗi dịch vụ có một cửa sổ riêng. Hai repo phải được lấy cùng đợt cập nhật. Lần cài đặt đầu cần Internet và đủ dung lượng cho môi trường Python, checkpoint và video tạm.

```text
Trình duyệt / Frontend → Backend 127.0.0.1:8000 → AI 127.0.0.1:8001
                                         └─────→ PostgreSQL 127.0.0.1:5432
```

Chỉ Backend cần được đưa ra Internet nếu dùng Frontend trên Vercel. AI và PostgreSQL luôn ở địa chỉ nội bộ. Máy Mac và Windows có thể cài cùng source, nhưng **chỉ một máy phục vụ `api.happybeans.cloud` tại một thời điểm**.

## 1. Chuẩn bị Windows

1. Cài **Python 3.11 64-bit**, kèm Python Launcher (`py`), và Git. Mở PowerShell mới, chạy `py -3.11 --version` và `git --version`. Không sao chép `.venv` từ Mac sang Windows.
2. Cài [PostgreSQL cho Windows](https://www.postgresql.org/download/windows/). Trong installer, giữ dịch vụ PostgreSQL chạy trên `127.0.0.1:5432` và ghi nhớ mật khẩu tài khoản `postgres`. Database ứng dụng sẽ được script tạo riêng.
3. Cài [FFmpeg bản Windows được trang dự án giới thiệu](https://ffmpeg.org/download.html) và [WebP utilities chứa `cwebp.exe`](https://developers.google.com/speed/webp/docs/precompiled). Thêm các thư mục chứa `ffmpeg.exe`, `ffprobe.exe`, `cwebp.exe` vào `PATH`, rồi **mở PowerShell mới**.
4. Cài hoặc cập nhật driver NVIDIA cho RTX 4050. `nvidia-smi` phải hiển thị GPU. Script AI dùng PyTorch 2.5.1 với wheel CUDA 12.4 theo [bảng phiên bản PyTorch](https://docs.pytorch.org/get-started/previous-versions/); không cần cài riêng CUDA Toolkit chỉ để chạy wheel. Nếu CUDA không hoạt động, kiểm tra driver theo [ghi chú tương thích CUDA 12.4 của NVIDIA](https://docs.nvidia.com/cuda/archive/12.4.0/cuda-toolkit-release-notes/index.html).

Kiểm tra công cụ:

```powershell
py -3.11 --version
nvidia-smi
where.exe ffmpeg
where.exe ffprobe
where.exe cwebp
Test-NetConnection 127.0.0.1 -Port 5432
```

`Test-NetConnection` phải báo `TcpTestSucceeded : True`. Nếu `where.exe` không thấy lệnh, sửa `PATH` trước khi cài Backend.

## 2. Lấy đúng hai repo

Ví dụ dùng thư mục không có dấu hoặc khoảng trắng để giảm lỗi đường dẫn của công cụ AI:

```powershell
New-Item -ItemType Directory -Force C:\CausalStream | Out-Null
Set-Location C:\CausalStream
git clone https://github.com/manhcopc/PBL6_CausualStream_AI.git ai
git clone https://github.com/manhcopc/PBL6_CausualStream_BE.git backend
```

Git chỉ chứa mã nguồn và metadata. **Trọng số Full075, Scratch110k, Edge không được đẩy lên Git**; cần nhận file từ chủ dự án hoặc tải Edge theo bước 4. Không đặt `.env`, mật khẩu PostgreSQL hay Tunnel token vào repo.

## 3. Cài môi trường AI và kiểm tra CUDA

```powershell
Set-Location C:\CausalStream\ai
py -3.11 scripts\setup.py --device cuda
.\.venv-portable\Scripts\python.exe -c "import torch; print(torch.__version__); print('CUDA:', torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'GPU unavailable')"
Copy-Item .env.example .env
notepad .env
```

Trong `.env`, dùng các dòng sau để kiểm tra CUDA với các model đã cài:

```dotenv
AI_HOST=127.0.0.1
AI_PORT=8001
INFERENCE_PROVIDER=mock
SCRATCH110K_DEVICE=cuda
CAUSAL_EDGE_DEVICE=cuda
CAUSAL_EDGE_MAX_TRACKS=2
```

`mock` chỉ là provider mặc định khi chưa chọn model; phiên chọn `full075`, `scratch110k` hoặc `causal_edge_live` vẫn nạp model thật. Nếu `torch.cuda.is_available()` là `False`, chưa thử model thật: kiểm tra `nvidia-smi` và cài lại môi trường bằng script `--device cuda`. Để thử CPU, tạo môi trường **khác** bằng `py -3.11 scripts\setup.py --device cpu --venv .venv-cpu`, đổi `SCRATCH110K_DEVICE=cpu`, `CAUSAL_EDGE_DEVICE=cpu` rồi chạy bằng `.\.venv-cpu\Scripts\python.exe scripts\local.py run`.

## 4. Đặt và xác minh trọng số AI

| Model | Đường dẫn trong `C:\CausalStream\ai` | Cách lấy |
| --- | --- | --- |
| Scratch110k | `models\scratch110k\cap_110k_best.pt` và `models\scratch110k\vocab_40k.json` | Nhận từ chủ dự án. |
| Full075 | Toàn bộ `PBL6_Full075_Test_077\model075\`, gồm `model.safetensors`, `full-manifest.json`, tokenizer và config | Nhận nguyên bundle từ chủ dự án. |
| Causal Edge | Các file trong `vendor\causal_edge_live_caption\output\` | Nhận nguyên thư mục đúng cấu trúc hoặc chạy downloader dưới đây. |

Chỉ cần cài checkpoint của model muốn thử. Với Edge, từ thư mục AI:

```powershell
Push-Location vendor\causal_edge_live_caption
& ..\..\.venv-portable\Scripts\python.exe -m scripts.download_weights --preset live
Pop-Location
```

Repo đã có ba file metadata Edge dạng JSON; downloader tải các checkpoint preset `live` và xác minh SHA-256. Nếu nhận `output.zip` từ chủ dự án, giải nén để các thư mục `pt_n1_part_a`, `pt_n2`, ... nằm **trực tiếp trong `vendor\causal_edge_live_caption\output`**; không đặt `output\output`. Edge có thể cần tải backbone từ Hugging Face khi nạp lần đầu.

Chạy kiểm tra cho model đã nhận, không bắt buộc kiểm tra `all` nếu chưa có đủ ba model:

```powershell
Set-Location C:\CausalStream\ai
.\.venv-portable\Scripts\python.exe scripts\verify_model_assets.py scratch110k
.\.venv-portable\Scripts\python.exe scripts\verify_model_assets.py causal_edge_live
# Chạy lệnh sau khi đã nhận Full075:
# .\.venv-portable\Scripts\python.exe scripts\verify_model_assets.py full075
.\.venv-portable\Scripts\python.exe scripts\local.py check
```

`OK` cho tất cả file của model nghĩa là bản sao đúng checksum trong `MODEL_ASSETS.json`. `assets ready` chỉ là đủ file; cần chạy một video thật mới xác nhận suy luận hoạt động. RTX 4050 có khoảng 6 GB VRAM nên bắt đầu Edge với `CAUSAL_EDGE_MAX_TRACKS=2`, mỗi lần một model. Nếu Edge hết VRAM, giảm `CAUSAL_EDGE_MAX_TRACKS` xuống 1; Full075 cũng có thể không vừa VRAM. Có thể thử CPU như bước 3 nhưng tốc độ sẽ chậm hơn. Chưa có benchmark Windows cho ba pipeline.

## 5. Tạo PostgreSQL và môi trường Backend

```powershell
Set-Location C:\CausalStream\backend
py -3.11 scripts\setup.py
.\.venv-portable\Scripts\python.exe scripts\configure_local.py --frontend-url http://127.0.0.1:5173
```

Script hỏi **mật khẩu tài khoản quản trị PostgreSQL** qua lời nhắc ẩn, tạo database `causalstream_local`, role ứng dụng riêng và file `.env.local-deploy`. Chạy bước này **một lần** trên database mới. Nếu đã có file cấu hình hoặc database, script dừng để tránh ghi đè; giữ file hiện có và chạy migration bên dưới. Giữ `.env.local-deploy` riêng tư, không gửi cho người khác.

```powershell
.\.venv-portable\Scripts\python.exe scripts\local.py migrate
.\.venv-portable\Scripts\python.exe scripts\local.py check
.\.venv-portable\Scripts\python.exe scripts\local.py create-user --email you@example.com
```

`check` phải báo database kết nối được và tìm thấy `ffmpeg`, `ffprobe`, `cwebp`. Lệnh tạo tài khoản hỏi mật khẩu ít nhất 12 ký tự qua lời nhắc ẩn. Khi chưa cấu hình SMTP, dùng tài khoản do script tạo; đăng ký công khai và quên mật khẩu cần máy gửi email riêng. Backend lưu video tạm trong `video-data\uploads`, ảnh lâu dài trong `video-data\evidence` và dữ liệu nghiệp vụ trong PostgreSQL. Cần sao lưu PostgreSQL **cùng** thư mục evidence.

## 6. Chạy hai dịch vụ và kiểm tra

Mở **PowerShell số 1** cho AI:

```powershell
Set-Location C:\CausalStream\ai
.\.venv-portable\Scripts\python.exe scripts\local.py run
```

Mở **PowerShell số 2** cho Backend:

```powershell
Set-Location C:\CausalStream\backend
.\.venv-portable\Scripts\python.exe scripts\local.py run
```

Mở **PowerShell số 3** để kiểm tra:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/healthz
Invoke-RestMethod http://127.0.0.1:8001/readyz
Invoke-RestMethod http://127.0.0.1:8000/readyz
Invoke-RestMethod http://127.0.0.1:8000/api/v1/models | ConvertTo-Json -Depth 6
```

`/readyz` của Backend cần có `backend: ONLINE` và `ai_service: ONLINE`. `real_model_ready: false` ở AI có thể xuất hiện trước khi model được chọn và nạp. Kiểm tra danh mục có `available: true` cho model muốn thử. Giữ hai cửa sổ PowerShell mở để xem log; **Ctrl+C** trong từng cửa sổ để dừng. Chỉ chạy một tiến trình AI và một tiến trình Backend, mỗi tiến trình một worker. Không cần mở cổng 8001 hoặc 5432 ra Internet.

## 7. Nếu dùng Frontend trên Vercel và domain API

Để thử hoàn toàn local, Frontend dev cần `VITE_AUTH_MODE=local` và `VITE_API_BASE_URL=http://127.0.0.1:8000`. Cookie xác thực của Backend có cờ `Secure`, nên hãy kiểm tra đăng nhập thực tế trên trình duyệt định dùng khi thử HTTP loopback; triển khai cho người dùng phải qua HTTPS.

Nếu dùng Frontend Vercel, hãy gắn Frontend vào **`https://happybeans.cloud` hoặc một subdomain HTTPS của `happybeans.cloud`** và chỉnh `.env.local-deploy` của Backend thành origin chính xác đó, ví dụ:

```dotenv
PUBLIC_FRONTEND_URL=https://happybeans.cloud
CORS_ALLOWED_ORIGINS=https://happybeans.cloud,http://127.0.0.1:5173
AI_SERVICE_URL=http://127.0.0.1:8001
```

Không thêm dấu `/` cuối origin. **Tên miền mặc định `*.vercel.app` khác site với `api.happybeans.cloud`**: Backend hiện đặt cookie `SameSite=Lax`, nên trình duyệt không gửi cookie đó trong các lệnh `fetch` khác site dù đã bật CORS/credentials. Muốn dùng tên miền Vercel mặc định phải đổi thiết kế xác thực; chỉ sửa CORS không đủ. Xem [quy tắc SameSite của MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie).

Khởi động lại Backend sau khi chỉnh file. Trên Cloudflare, tạo connector Tunnel riêng cho máy Windows và trỏ hostname API đang dùng (`api.happybeans.cloud`) tới `http://127.0.0.1:8000`. Dùng hướng dẫn cài [cloudflared cho Windows](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/as-a-service/windows/) hoặc lệnh connector do dashboard cấp; giữ token ngoài Git. Chỉ chuyển route production khi Backend Windows đã trả `/readyz` local và ngừng connector Mac cũ. Frontend Vercel cần `VITE_API_BASE_URL=https://api.happybeans.cloud`, `VITE_AUTH_MODE=local`; nếu thay biến Vercel thì cần deploy lại Frontend.

Máy Windows dùng database riêng. Khi chuyển API từ Mac sang Windows, tài khoản, lịch sử và ảnh cũ **không tự chuyển theo**. Muốn giữ chúng phải chuyển bản sao PostgreSQL và `video-data\evidence` nhất quán trước khi đổi route. Nếu bắt đầu dự án mới, tạo tài khoản mới trên Windows. Máy cần bật nguồn và có mạng để Frontend Vercel gọi được API.

## 8. Lỗi thường gặp và cập nhật

| Hiện tượng | Kiểm tra trước |
| --- | --- |
| `py -3.11` không tồn tại | Cài Python 3.11 64-bit và Python Launcher, mở PowerShell mới. |
| `ModuleNotFoundError` | Dùng đúng `.venv-portable\Scripts\python.exe` của từng repo; chạy lại `scripts\setup.py`. |
| `CUDA: False` | `nvidia-smi`, driver NVIDIA, môi trường được cài bằng `--device cuda`; không dùng wheel CPU. |
| AI báo model `assets missing` | Kiểm tra đường dẫn và SHA-256 bằng `verify_model_assets.py`; Git không chứa checkpoint. |
| Backend báo AI `OFFLINE` | AI phải chạy trên `127.0.0.1:8001`; kiểm tra cửa sổ log AI và `AI_SERVICE_URL`. |
| Backend thiếu `ffmpeg`, `ffprobe` hoặc `cwebp` | Thêm thư mục `.exe` vào `PATH`, mở PowerShell mới rồi chạy `scripts\local.py check`. |
| PostgreSQL không kết nối | Kiểm tra dịch vụ PostgreSQL, cổng 5432 và mật khẩu đã nhập khi tạo `.env.local-deploy`. |
| Cổng 8000/8001 đã dùng | Dừng tiến trình hoặc dịch vụ cũ trước khi chạy thêm một bản. |
| CUDA hết VRAM | Chỉ thử một model một lúc; giảm `CAUSAL_EDGE_MAX_TRACKS` xuống 1–2 hoặc thử CPU. |

Để cập nhật: kết thúc phiên đang chạy, dừng Backend và AI, `git pull` trong **cả hai repo**, chạy lại `scripts\setup.py` nếu dependencies thay đổi, chạy `scripts\local.py migrate` ở Backend, rồi mở AI trước và Backend sau. Không chạy `configure_local.py` lần hai. Hiện chưa kiểm thử thực tế trên máy Windows đích; bước `assets ready` và `/readyz` cần được xác nhận tại máy đó, rồi mới thử video thật.

**Lưu ý về Frontend hiện tại:** luồng upload video còn lỗi khi rời trang hoặc reload và có thể để session ở `CREATED`; việc cài Backend/AI trên Windows không tự sửa lỗi Frontend này.
