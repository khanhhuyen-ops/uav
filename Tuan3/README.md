# Tuan3 · Mô phỏng UAV tìm đường bằng A*

UAV xuất phát từ một trạm, đi qua tất cả ô nhiệm vụ rồi kết thúc tại trạm đích. Mô phỏng cho phép chỉnh lưới, chạy A* trên bản đồ đang mở và xem lại từng bước tìm kiếm, sau đó từng bước di chuyển của UAV.

## Chạy trên PowerShell

```powershell
Set-Location 'D:\abcdetuhoc\VTKH_prd\uav\Tuan3'
python .\main.py
```

Có thể sao chép riêng thư mục **Tuan3** sang máy khác. Mở PowerShell tại thư mục đã sao chép và chạy `python .\main.py` bằng Python 3.10 trở lên có Tkinter. Các mô-đun của dự án đều dùng thư viện chuẩn của Python. Trong VS Code, có thể mở `main.py` và chọn **Run Python File**.

Dùng bản đồ mẫu trong terminal khi cần kiểm tra nhanh hoặc đọc toàn bộ các bước.

```powershell
python .\main.py --no-plot
python .\main.py --trace
```

Nếu đang ở thư mục `uav`, chạy `python -m Tuan3.main` hoặc `python .\Tuan3\main.py`.

## Sửa bản đồ và xem từng bước

1. Chọn công cụ ở khung **Chỉnh sửa bản đồ** rồi bấm vào ô trên lưới. Dùng **Ô trống** hoặc chuột phải để xóa nội dung ô. Để dời vật cản hoặc nhiệm vụ, xóa ô cũ rồi đặt vào ô mới.
2. Chọn **Trạm** để tạo một ô mã `2`. Sau đó chọn **Chọn xuất phát** hoặc **Chọn đích** và bấm vào trạm muốn gán. Có thể đặt thêm các trạm trung gian. Khi thay hoặc xóa một ô đang dùng làm đầu mút, vai trò của ô đó được gỡ và cần gán lại.
3. Bấm **Chạy A***. Ở bước 0, trạng thái xuất phát nằm trong hàng đợi `OPEN`. Bấm **Bước tiếp** để xem trạng thái được xét, giá trị `g, h, f`, tập tiến độ `H` và các ô kề được cập nhật. Dấu chấm thể hiện một ô có trạng thái đang chờ hoặc đã xét. Một ô có thể mang cả hai dấu khi các trạng thái có tiến độ khác nhau.
4. Bấm **Phát** để xem liên tục hoặc dùng **Tạm dừng**, **Bước trước** và thanh trượt để tua. Khi A* dựng được tuyến, lưới hiện nét đứt cho đường dự kiến. Bấm **Đường bay** để tới đầu chuyến bay. Đường đã bay chuyển sang màu xanh dương, ô nhiệm vụ đã hoàn thành chuyển sang xanh lá.
5. Dùng **Lưu JSON** để giữ bố cục vừa chỉnh và **Mở JSON** để nạp lại. Trạng thái tìm kiếm được tính lại khi bấm **Chạy A***. Có thể lưu bản đồ đang chỉnh dở với một đầu mút chưa được gán.

### Kịch bản mẫu

Bản đồ mẫu có `7 × 10` ô, trạm xuất phát `(0, 0)`, trạm đích `(6, 9)` và ba nhiệm vụ. A* dựng tuyến **23 bước**.

| Bước bay | Vị trí | Tiến độ |
| ---: | --- | --- |
| 0 | `(0, 0)` | Xuất phát, `H = ∅` |
| 3 | `(2, 1)` | Hoàn thành NV1 |
| 7 | `(2, 5)` | Hoàn thành NV2 |
| 13 | `(5, 2)` | Hoàn thành NV3 |
| 23 | `(6, 9)` | Đến trạm đích, `H = T` |

Thử đặt vật cản tại `(4, 2)` rồi chạy lại. Ô NV3 bị cô lập và ứng dụng báo `NO_PATH`. Xóa vật cản vừa đặt để mở lại lối vào nhiệm vụ.

## Mô hình lưới

Gọi `G` là tập ô của lưới `M` hàng, `N` cột. Cạnh ô `d` được nhập theo mét, diện tích toàn bản đồ là `M × N × d²` m². Tọa độ `q = (hàng, cột)` bắt đầu từ `0`, hàng tăng từ trên xuống, cột tăng từ trái sang phải.

| Mã | Loại ô | Quy tắc |
| ---: | --- | --- |
| `-1` | Vật cản hoặc vùng loại trừ | UAV không thể vào |
| `0` | Ô trống | UAV có thể đi qua |
| `1` | Nhiệm vụ | Hoàn thành ngay lần đầu UAV vào ô |
| `2` | Trạm | Có thể đi qua hoặc gán vai trò xuất phát, đích |

`O` là tập vật cản và `R` là tập ô loại trừ. Các ô hợp lệ nằm trong `G \ (O ∪ R)`. Mỗi bước đi lên, phải, xuống hoặc trái đến một ô hợp lệ và có chi phí `1`.

`T` là tập ô nhiệm vụ. Trạng thái tìm kiếm là `(q, H)`, với `H` là tập nhiệm vụ đã hoàn thành trên đường đến `q`. Mã ô nhiệm vụ vẫn là `1` trong suốt mô phỏng. UAV có thể quay lại cùng vị trí với `H` lớn hơn, hoặc đi qua trạm đích sớm và quay lại khi `H = T`. Trạm xuất phát có thể đồng thời là trạm đích để mô phỏng chuyến bay khứ hồi.

## A* dựng đường như thế nào

1. Đưa trạng thái `(trạm xuất phát, ∅)` vào `OPEN`. Hàng đợi ưu tiên trạng thái có `f = g + h` nhỏ nhất. `g` là số bước đến trạng thái đó. Khi cùng `f`, thuật toán ưu tiên `h` nhỏ hơn, rồi theo thứ tự đưa vào hàng đợi.
2. Ước lượng `h` bằng khoảng cách Manhattan. Với mỗi nhiệm vụ `t` còn lại, cộng khoảng cách từ vị trí hiện tại đến `t` và từ `t` đến đích. Lấy giá trị lớn nhất trong các tổng này. Khi hết nhiệm vụ, chỉ dùng khoảng cách Manhattan đến đích. Mọi tuyến hợp lệ còn lại phải đi qua từng `t` trước khi kết thúc và có thể cần vòng qua vật cản. Do đó `h` là cận dưới của số bước còn lại.
3. Xét bốn ô kề hợp lệ. Nếu ô kề có nhiệm vụ, thêm tọa độ của nó vào `H` của trạng thái mới. Với mỗi trạng thái mới hoặc có `g` nhỏ hơn, lưu trạng thái cha và cập nhật `OPEN`.
4. Khi lấy được `(trạm đích, T)` khỏi `OPEN`, lần ngược qua các trạng thái cha rồi đảo thứ tự để có tuyến bay ít bước nhất. Nếu `OPEN` cạn, trả `NO_PATH`.

Hai trạng thái tại cùng một ô có thể có các tập `H` khác nhau. Với `k` nhiệm vụ, mỗi ô hợp lệ có tối đa `2^k` trạng thái. Bản đồ nhỏ với ít nhiệm vụ phù hợp để quan sát từng bước.

## Tạo bản đồ riêng bằng JSON

Mỗi dòng trong `cells` ứng với một hàng của lưới. Các hàng có cùng số cột. Điền tọa độ hai trạm vào `start` và `goal`. Có thể dùng `null` cho đầu mút đang chỉnh dở. `cell_size` mặc định là `1` m và `restricted` là danh sách tùy chọn. Tọa độ trong `restricted` phải ở ô mã `0` hoặc `-1` và được chuẩn hóa thành `-1` trong bản đồ tổng hợp.

```json
{
  "cells": [
    [2, 0, -1, 0],
    [0, 1,  0, 2],
    [0, 0, -1, 0]
  ],
  "start": [0, 0],
  "goal": [1, 3],
  "cell_size": 1.5,
  "restricted": [[2, 2]]
}
```

Lưu nội dung trên tại `Tuan3\bando.json`, rồi chạy từ thư mục `Tuan3`.

```powershell
python .\main.py --map .\bando.json
python .\main.py --map .\bando.json --trace
```

## Dùng từ Python và kiểm thử

Ví dụ bên dưới chạy từ thư mục `Tuan3`. `result.path` chứa tọa độ, `result.route` chứa trạng thái đầy đủ và `result.history` chứa các lần xét trạng thái nếu bật ghi bước.

```python
from agent import Agent
from astar import astar
from grid_map import GridMap

grid = GridMap([[2, 2, 1]])
result = astar(grid, Agent(start=(0, 0), goal=(0, 1)), record_steps=True)
print(result.status, result.path)  # FOUND ((0, 0), (0, 1), (0, 2), (0, 1))
```

| Tệp | Nhiệm vụ |
| --- | --- |
| `grid_map.py` | Kiểm tra lưới, chỉnh ô, đọc và lưu JSON |
| `agent.py` | Tọa độ và hai trạm của UAV |
| `astar.py` | Trạng thái mở rộng, tìm kiếm và dựng đường |
| `visualization.py` | Chỉnh bản đồ và phát lại trên Tkinter |
| `main.py` | Mở giao diện hoặc chạy trong terminal |

```powershell
python -m unittest -v
```
