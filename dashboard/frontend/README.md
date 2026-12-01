# AGV Control Center — frontend (React)

React 19 + Vite + TypeScript + Tailwind (thành phần kiểu shadcn/ui: cva + Radix) + Recharts + Framer Motion + Lucide.
Chỉ là **giao diện**: mọi dữ liệu và lệnh đi qua backend FastAPI sẵn có (`dashboard/app`). Không chạy Node trên Pi.

## Chạy khi phát triển (laptop)
```sh
export PATH=$HOME/.local/node/bin:$PATH        # Node cài trong ~/.local/node
cd dashboard && sh scripts/run_dev.sh          # backend :8000 + xe GIẢ LẬP (dữ liệu gắn nhãn "Giả lập")
cd dashboard/frontend && npm install && npm run dev     # http://localhost:5173 (proxy /api, /ws -> :8000)
```

## Build và chạy thật
```sh
cd dashboard/frontend && npm run build        # -> dist/
rsync -a dist/ nhom6@<pi>:agv_dashboard/frontend/dist/
```
FastAPI tự phục vụ `frontend/dist` tại `/` (giao diện cũ vẫn ở `/classic`). Mở `http://<ip-pi>:8000`.

## Biến môi trường (`.env`, xem `.env.example`)
- `VITE_API_BASE_URL` — để trống = cùng máy chủ. Chỉ đặt khi frontend chạy khác máy backend.
- `VITE_WS_URL` — để trống = tự suy ra (`ws://<host>/ws/live`).
- `VITE_BACKEND` — chỉ cho `npm run dev`: địa chỉ backend để proxy.

## Kiểm thử
```sh
npm run typecheck && npm test
# render toàn app với backend thật đang chạy (bắt lỗi runtime):
AGV_TEST_BACKEND=http://127.0.0.1:8000 AGV_TEST_COOKIE=<agv_session> npm test
```

## Nguyên tắc
- Không hiển thị số giả như số đo: thiếu dữ liệu → `N/A` / `CAMERA OFFLINE` / "chưa đo"; dữ liệu từ bộ giả lập (`version: sim`) có nhãn **Giả lập**.
- Lệnh chỉ là **yêu cầu**: giao diện chờ xe trả `ACCEPTED` / `REJECTED` / `EXPIRED`, không tự coi là thành công.
- Nút bị khóa khi backend mất kết nối, xe offline, đang dừng khẩn / lỗi, hoặc chưa có lệnh backend tương ứng (di chuyển tay).

## Cấu trúc
`src/services` (api.ts, websocket.ts) · `src/hooks` (useRobot: trạng thái WS + polling dự phòng; useCommand; useMission) ·
`src/components/{layout,dashboard,maps,sensors,controls,charts,ui,common}` · `src/pages/*` (9 trang + Login) · `src/types/robot.ts`.
