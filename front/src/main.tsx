import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, HashRouter } from 'react-router-dom'
import App from './App'
import { PAGES_DEMO } from './pages-mode'
import './style.css'
import './navigation.css'
import './agent-group.css'
import './brand-theme.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>{PAGES_DEMO ? <HashRouter><App /></HashRouter> : <BrowserRouter><App /></BrowserRouter>}</React.StrictMode>,
)
