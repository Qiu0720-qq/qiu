# RTK + 机器人全站仪 Wi-Fi 数据接入 Server MVP

这是一个面向 Windows 10/11 的本地接入服务 MVP，用于通过 Wi-Fi 接收 RTK 接收机与机器人全站仪数据，并统一输出 HTTP API、WebSocket 实时推送和简易 Web 页面。

当前版本同时支持两种运行方式：

- 开发调试：使用 Python 直接运行
- 部署运行：使用 PyInstaller 打包为 `dist/RTKServer/` 目录后运行 `RTKServer.exe`

## 1. 当前项目结构

```text
.
├─app
│  ├─adapters
│  │  ├─rtk
│  │  │  ├─adapter.py
│  │  │  └─parser.py
│  │  └─total_station
│  │     ├─base.py
│  │     └─generic_ascii_adapter.py
│  ├─routers
│  │  ├─devices.py
│  │  ├─observations.py
│  │  └─system.py
│  ├─services
│  │  ├─broadcaster.py
│  │  ├─device_manager.py
│  │  ├─log_service.py
│  │  └─storage.py
│  ├─utils
│  │  ├─responses.py
│  │  └─time.py
│  ├─config.py
│  ├─database.py
│  ├─main.py
│  ├─models.py
│  ├─runtime.py
│  └─schemas.py
├─data
├─logs
├─raw
├─scripts
│  ├─simulate_rtk.py
│  └─simulate_total_station.py
├─tests
│  ├─test_generic_ascii_parser.py
│  └─test_nmea_parser.py
├─web
│  ├─app.js
│  ├─index.html
│  └─style.css
├─build_exe.bat
├─config.yaml
├─config.yaml.example
├─install_service.bat
├─requirements.txt
├─run.bat
└─README.md
```

## 2. 运行与部署设计

### 2.1 外置配置

- 运行配置始终使用外部 `config.yaml`
- 源码运行时，默认读取项目根目录的 `config.yaml`
- 打包运行时，默认读取 `RTKServer.exe` 同目录下的 `config.yaml`
- 如果 `config.yaml` 不存在，程序会尝试用 `config.yaml.example` 自动生成

### 2.2 目录策略

程序启动时会自动创建以下目录：

- `logs/`
- `data/`
- `raw/`

其中：

- 日志默认写入 `logs/app.log`
- sqlite 默认写入 `data/app.db`
- 原始报文默认写入 `raw/YYYY-MM-DD/<device_id>.log`
- 解析后的 JSONL 默认写入 `data/parsed/YYYY-MM-DD/<device_id>.jsonl`

这些路径都按“部署根目录”解析：

- 源码运行：相对当前项目根目录
- EXE 运行：相对 `RTKServer.exe` 所在目录

### 2.3 静态页面策略

- 源码运行时，静态文件读取项目下的 `web/`
- PyInstaller 打包后，程序优先读取 `RTKServer.exe` 同目录下的 `web/`
- 如果外部 `web/` 缺失，程序再回退到打包进 bundle 的内置静态资源
- Web 页面访问方式不变：`http://127.0.0.1:8000/`

## 3. 环境要求

- Windows 10 / Windows 11
- 工控机或笔记本均可运行
- Python 3.11 优先
- 当前代码也兼容 Python 3.12

## 4. 安装依赖

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`requirements.txt` 已包含：

- FastAPI
- uvicorn
- pydantic
- PyYAML
- pytest
- PyInstaller

## 5. 配置文件

根目录示例文件：

- `config.yaml.example`
- `config.yaml`

关键配置项：

- `server.host` / `server.port`
- `database.sqlite_path`
- `logging.file`
- `devices`
- `devices[].protocol`
- `devices[].timeout`
- `devices[].reconnect_interval`
- `devices[].parse_rules`
- `storage.save_raw_messages`
- `storage.save_parsed_messages`

默认联调配置：

- RTK：UDP 监听 `0.0.0.0:9001`
- 全站仪：TCP Client 连接 `127.0.0.1:9101`

## 6. 笔记本调试运行

这是开发阶段推荐方式。

### 6.1 启动服务

```powershell
python -m app.main
```

或者直接双击：

```text
run.bat
```

`run.bat` 会自动：

- 创建 `.venv`
- 安装依赖
- 补齐 `logs/`、`data/`、`raw/`
- 若缺少配置则复制 `config.yaml.example` 为 `config.yaml`
- 启动服务

如果你把同一个 `run.bat` 复制到 `dist\RTKServer\` 目录，它会优先直接启动同目录下的 `RTKServer.exe`。

### 6.2 启动模拟器联调

启动 RTK 模拟器：

```powershell
python scripts\simulate_rtk.py --host 127.0.0.1 --port 9001 --interval 1.0
```

启动全站仪模拟器：

```powershell
python scripts\simulate_total_station.py --host 127.0.0.1 --port 9101 --interval 1.0
```

### 6.3 打开页面

- Web 页面：[http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- API 文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## 7. 工控机 EXE 部署运行

这是现场部署推荐方式。

### 7.1 先在开发机打包

运行：

```text
build_exe.bat
```

打包完成后生成：

```text
dist\RTKServer\
```

目录内会包含：

- `RTKServer.exe`
- `config.yaml.example`
- `config.yaml`（如果项目根目录已有正式配置，会一并复制过去；否则复制示例配置）
- `README.md`
- `run.bat`
- `install_service.bat`
- `web\`
- 打包后的 Python 运行时与依赖

### 7.2 拷贝到工控机

将整个 `dist\RTKServer\` 目录完整复制到工控机，例如：

```text
D:\RTKServer\
```

不要只拷贝 exe。

### 7.3 工控机运行

在工控机上：

1. 修改 `config.yaml`
2. 双击 `RTKServer.exe`
3. 程序会自动创建：
   - `logs\`
   - `data\`
   - `raw\`
4. 浏览器访问：
   - `http://127.0.0.1:8000/`

### 7.4 工控机场景建议

- 将目录放到固定磁盘路径，不要频繁移动
- 将 Windows 防火墙放通服务端口
- 如果设备通过局域网接入，确认工控机网卡与设备在同网段
- 推荐把 `logs/` 与 `data/` 纳入现场备份

## 8. PyInstaller 打包说明

### 8.1 打包脚本

项目已提供：

- `build_exe.bat`

该脚本会：

- 创建或复用 `.venv`
- 安装依赖
- 清理旧的 `build/` 和 `dist/RTKServer/`
- 使用 `PyInstaller --onedir` 打包
- 把 `web/` 静态资源同时打进 bundle，并额外复制到 `dist/RTKServer/web/`
- 复制 `config.yaml.example`
- 如果项目根目录存在 `config.yaml`，则复制当前配置到 `dist/RTKServer/config.yaml`
- 复制 `run.bat` 与 `install_service.bat`
- 补充 FastAPI / Uvicorn 常见动态导入的 hidden imports
- 确保输出目录是 `dist/RTKServer/`

### 8.2 打包结果

目标输出不是单文件 exe，而是目录结构：

```text
dist\RTKServer\
```

这样更方便：

- 携带外置 `config.yaml`
- 保留静态资源
- 现场替换配置
- 便于排查问题

### 8.3 服务注册脚本

项目额外提供：

- `install_service.bat`

当前它是一个预留脚本，给后续注册 Windows 服务留入口。现阶段推荐先手动运行 EXE，或者后续用 NSSM 之类工具托管。

## 9. API 示例

健康检查：

```powershell
curl http://127.0.0.1:8000/health
```

设备列表：

```powershell
curl http://127.0.0.1:8000/devices
```

手动连接设备：

```powershell
curl -X POST http://127.0.0.1:8000/devices/ts_generic_1/connect
```

手动断开设备：

```powershell
curl -X POST http://127.0.0.1:8000/devices/ts_generic_1/disconnect
```

最新观测：

```powershell
curl http://127.0.0.1:8000/observations/latest
```

历史观测：

```powershell
curl "http://127.0.0.1:8000/observations?source=rtk&limit=20"
```

最新位置解：

```powershell
curl http://127.0.0.1:8000/positions/latest
```

热重载配置：

```powershell
curl -X POST http://127.0.0.1:8000/config/reload
```

所有 API 统一返回：

```json
{
  "success": true,
  "message": "ok",
  "data": {}
}
```

## 10. 异常、日志与优雅关闭

当前实现已处理：

- 设备连接失败
- Wi-Fi / Socket 断开
- 数据格式错误
- 超时
- 自动重连失败
- 非法报文
- WebSocket 客户端断开
- 后台 asyncio 任务异常

错误信息会写入：

- `logs/app.log`
- sqlite `system_logs` 表

启动期异常还会额外写入：

- `logs/bootstrap.log`

程序关闭时会：

- 通知适配器停止
- 优雅关闭 TCP/UDP socket
- 等待设备任务退出
- 超时后再取消残留任务
- 停止 WebSocket 广播任务
- 关闭 sqlite 连接

## 11. 常见故障排查

### 11.1 工控机上 EXE 启动后没有页面

- 检查 `config.yaml` 中的 `server.port`
- 检查本机防火墙
- 检查 `logs/app.log`

### 11.2 工控机换目录后无法启动

- 确认复制的是整个 `dist/RTKServer/` 目录
- 不要只复制 `RTKServer.exe`

### 11.3 配置改了但没有生效

- 调用 `POST /config/reload`
- 如果改的是 host、port、数据库路径、日志路径，建议重启程序

### 11.4 数据没入库

- 检查 `data/app.db`
- 检查 `logs/app.log`
- 检查设备是否在线

## 12. 后续扩展建议

- 在 `app/adapters/total_station/` 下继续增加 Leica / Topcon / Trimble / Sokkia 协议适配器
- 在 `app/adapters/rtk/` 下补 RTCM / NTRIP
- 在 `app/services/` 中增加坐标转换与融合服务
- 后续若需要 Windows 服务化，可在 `install_service.bat` 基础上接入 NSSM 或 pywin32 服务包装

## 13. RTK TCP 接入配置说明

当前 RTK 已按“设备主动向本机推送 TCP NMEA”方式接入。

推荐配置：

- `devices[].protocol`: `tcp_server`
- `devices[].port`: `9001`
- `devices[].ip`:
  - 推荐 `0.0.0.0`，表示本机所有网卡都监听该端口，适合笔记本和工控机现场部署
  - 如果你明确只想绑定某张网卡，也可以写具体本机 IP，例如 `192.168.110.77`

为什么这里选 `tcp_server`，而不是 `tcp_client`：

- 你的 RTK 当前配置是“主动输出到 `192.168.110.77:9001`”
- 这表示 RTK 是主动发起连接的一端
- 所以本地 server 应该作为 TCP 接收端监听端口，等待 RTK 连入

RTK 端建议设置：

- 目标 IP：填本机网卡 IP，例如 `192.168.110.77`
- 目标端口：`9001`
- 数据格式：NMEA
- 输出语句：至少启用 `GGA`、`RMC`
- 如果设备支持，也建议启用 `GST`、`VTG`、`ZDA`

当前 RTK TCP 接入日志会在 `logs/app.log` 中看到类似内容：

- `RTK TCP server started`
- `RTK TCP client connected`
- `NMEA received`
- `RTK NMEA parse failed`

页面中的 GNSS / RTK 面板会显示：

- latitude
- longitude
- altitude
- fix type
- satellites
- hdop
- quality
- timestamp
- raw NMEA

## 14. RTK Bluetooth Serial 接入配置说明

当前版本已支持 RTK 通过 Windows 蓝牙虚拟串口接入，适用于笔记本通过蓝牙与 RTK 建立 COM 串口后，本地服务直接读取串口 ASCII / NMEA 数据。

推荐配置：

- `devices[].protocol`: `bluetooth_serial`
- `devices[].com_port`: 先测试 `COM6`，如果无数据再改为 `COM7`
- `devices[].baudrate`: `115200`
- `devices[].bt_mac`: `A8:41:F4:F2:5C:86`
- `devices[].auth_required`: `true`

串口连接后，服务会自动发送以下命令，且都以 `CRLF` 结尾：

```text
VERSION <POLYCRC32(bt_mac)>\r\n
devinfo\r\n
```

当前服务会持续读取并处理：

- `#version,...`
- `#devinfo,...`
- `GPGGA`
- `GPRMC`
- `GPGSV`
- `GPGSA`
- 其他原始 ASCII 报文

页面中的 RTK 状态会显示：

- `disconnected`
- `connecting`
- `authenticating`
- `connected`
- `auth_failed`
- `receiving`

现场调试建议：

1. 先在 Windows 设备管理器确认蓝牙虚拟串口候选为 `COM6`、`COM7`
2. 在 `config.yaml` 中先填 `COM6`
3. 启动 `run.bat`
4. 观察 `logs/app.log` 是否出现：
   - `opening COM port`
   - `VERSION auth sent`
   - `VERSION auth OK/NG`
   - `devinfo sent`
   - `NMEA received`
5. 如果 COM6 能打开但始终没有任何 `#version`、`#devinfo` 或 NMEA 数据，则切换到 `COM7` 再试

如果现场协议确认 `POLYCRC32` 的表示方式与当前实现不同，只需要调整 `app/utils/polycrc32.py` 中的单个工具函数即可，不影响其余 RTK / Total Station 接入架构。
