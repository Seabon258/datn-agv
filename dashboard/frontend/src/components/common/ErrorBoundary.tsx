import { Component, type ReactNode } from 'react'

/** Loi giao dien -> hien thong bao (khong de trang trang). Nut E-STOP phan cung / file STOP tren xe khong phu thuoc web. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { err: Error | null }> {
  state = { err: null as Error | null }
  static getDerivedStateFromError(err: Error) { return { err } }
  render() {
    if (!this.state.err) return this.props.children
    return (
      <div style={{ padding: 32, color: '#18212F', fontFamily: 'system-ui' }}>
        <h2 style={{ color: '#D92D3A' }}>Giao diện gặp lỗi</h2>
        <p>Xe không phụ thuộc giao diện web. Tải lại trang (F5). Nếu cần dừng xe: nút dừng khẩn trên xe hoặc tạo file ~/agv/STOP.</p>
        <pre style={{ whiteSpace: 'pre-wrap', color: '#536176', fontSize: 12 }}>{String(this.state.err)}{'\n'}{String(this.state.err?.stack ?? '')}</pre>
        <button onClick={() => location.reload()} style={{ marginTop: 12, padding: '8px 16px' }}>Tải lại</button>
      </div>
    )
  }
}
