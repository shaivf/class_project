# Reliable UDP File Transfer

一个精简的 Python UDP 文件传输项目。项目在 UDP 之上实现序号、ACK、校验和超时重传，用于演示可靠传输机制，并生成简单性能日志和 SVG 图表。

## 功能

- 客户端发送文件，服务端接收并还原文件。
- 使用停止等待 ARQ：发送一个包，等待对应 ACK，再发送下一个包。
- 每个包包含 CRC32 校验，损坏包不会被接收。
- 支持 `--drop-rate` 模拟发送端丢包，观察重传行为。
- 传输日志写入 `logs/communication.csv`。
- 可用标准库生成 `logs/performance.svg`，不依赖第三方库。

## 目录

```text
DistributedSocketProject/
├── client/p2p_client.py
├── server/p2p_server.py
├── protocols/reliable_udp.py
├── visualization/plot_performance.py
├── logs/
└── README.md
```

## 运行

启动服务端：

```cmd
python server/p2p_server.py
```

发送文件：

```cmd
python client/p2p_client.py README.md
```

只接收一个文件后退出，适合测试：

```cmd
python server/p2p_server.py --once --port 19001 --output received
python client/p2p_client.py README.md --port 19001
```

模拟 10% 丢包：

```cmd
python client/p2p_client.py README.md --drop-rate 0.1
```

生成性能图：

```cmd
python visualization/plot_performance.py
```

## 协议说明

包结构：

```text
magic | version | type | seq | total | checksum | payload
```

传输流程：

1. 客户端发送 START 包，包含文件名和分片数。
2. 服务端返回 ACK。
3. 客户端逐个发送 DATA 包。
4. 服务端按序写入文件并确认。
5. 客户端发送 END 包，服务端确认后结束传输。

## 项目作用

本项目用于理解 UDP 不可靠传输、ACK 确认、超时重传、丢包恢复和性能统计。代码保持小规模，适合课程展示、实验报告和后续改造。

## 可扩展方向

- 滑动窗口：提升吞吐量。
- 多客户端：按客户端地址维护会话。
- 双向传输：客户端和服务端都支持收发。
- 断点续传：记录已确认分片。
- 加密传输：对 payload 加密。
