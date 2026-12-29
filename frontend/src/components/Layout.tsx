import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar'
import Header from './Header'
import RightPanel from './RightPanel'

/** Stays in place while the page inside it changes. */
export default function Layout() {
  const { pathname } = useLocation()

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Sidebar />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <Header />
        <div className="flex min-h-0 flex-1">
          <Outlet />
          {/* The chat page uses this space to show the law itself */}
          {pathname !== '/chat' && <RightPanel />}
        </div>
      </div>
    </div>
  )
}
