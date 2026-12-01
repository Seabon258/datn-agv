import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { ErrorBoundary } from './components/common/ErrorBoundary'
import './index.css'

// Chup man hinh tu dong (?shot): giu su kien load ~4 s de du lieu kip hien (giong giao dien cu)
if (location.search.includes('shot')) {
  const im = new Image()
  im.style.display = 'none'
  im.src = (import.meta.env.VITE_API_BASE_URL || '') + '/_shot_delay?ms=4500'
  document.body.appendChild(im)
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary><App /></ErrorBoundary>
  </StrictMode>,
)

// loi ngoai React (module, promise) -> hien len man hinh thay vi trang trang
window.addEventListener('error', (e) => {
  if (document.getElementById('root')?.childElementCount) return
  document.body.insertAdjacentHTML('beforeend', `<pre style="color:#F04452;padding:24px;white-space:pre-wrap">${String(e.message)}\n${String(e.error?.stack ?? '')}</pre>`)
})
