import type { ReactNode } from 'react';
import { Link, Outlet, useLocation } from 'react-router';
import type { LucideIcon } from 'lucide-react';
import {
  Shield,
  FileText,
  Users,
  MessageSquare,
  ShieldCheck,
  LogOut,
  MoreVertical,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { Avatar, AvatarFallback } from './ui/avatar';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from './ui/dropdown-menu';
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarSeparator,
  SidebarTrigger,
  useSidebar,
} from './ui/sidebar';
import './Layout.css';

interface NavigationItem {
  name: string;
  href: string;
  icon: LucideIcon;
}

function WorkspaceNavigation({
  items,
  pathname,
}: {
  items: NavigationItem[];
  pathname: string;
}) {
  const { setOpenMobile } = useSidebar();

  return (
    <SidebarGroup>
      <SidebarGroupLabel>Workspace</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const Icon = item.icon;
            return (
              <SidebarMenuItem key={item.href}>
                <SidebarMenuButton
                  render={
                    <Link
                      to={item.href}
                      aria-current={pathname === item.href ? 'page' : undefined}
                      onClick={() => setOpenMobile(false)}
                    />
                  }
                  isActive={pathname === item.href}
                  tooltip={item.name}
                >
                  <Icon aria-hidden="true" />
                  <span>{item.name}</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}

export function Layout({ children }: { children?: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const location = useLocation();
  const isChat = location.pathname === '/';
  const canUseChat = user?.role === 'user' || user?.role === 'hr_manager';

  const navigation: NavigationItem[] = [
    ...(canUseChat
      ? [{ name: 'AI Chat', href: '/', icon: MessageSquare }]
      : []),
    { name: 'Documents', href: '/documents', icon: FileText },
    ...(isAdmin
      ? [
          { name: 'User management', href: '/admin/users', icon: Users },
          { name: 'Audit trail', href: '/admin/audit', icon: ShieldCheck },
        ]
      : []),
  ];

  return (
    <div
      className={`workspace-shell ${isChat ? 'workspace-shell-chat' : 'workspace-shell-secondary'}`}
    >
      <SidebarProvider className="h-full min-h-0">
        <Sidebar collapsible="icon" variant="sidebar">
          <SidebarHeader className="p-3">
            <div className="workspace-brand-row group-data-[collapsible=icon]:justify-center">
              <Link
                to="/"
                className="workspace-brand group-data-[collapsible=icon]:hidden"
                aria-label="VaultRAG home"
              >
                <span className="workspace-brand-icon">
                  <Shield aria-hidden="true" />
                </span>
                <span className="workspace-brand-name">VaultRAG</span>
              </Link>
              <SidebarTrigger className="sidebar-control" />
            </div>
          </SidebarHeader>

          <SidebarContent>
            <WorkspaceNavigation
              items={navigation}
              pathname={location.pathname}
            />
          </SidebarContent>

          <SidebarFooter className="p-3">
            <div className="workspace-security-note group-data-[collapsible=icon]:hidden">
              <ShieldCheck aria-hidden="true" />
              <span>
                <strong>Private workspace</strong>
                <small>Access is permission-aware</small>
              </span>
            </div>
            <SidebarSeparator />
            <DropdownMenu>
              <DropdownMenuTrigger
                render={<SidebarMenuButton size="lg" className="h-auto py-2" />}
              >
                <Avatar className="size-8">
                  <AvatarFallback>
                    {(user?.email?.[0] || 'U').toUpperCase()}
                  </AvatarFallback>
                </Avatar>
                <span className="min-w-0 flex-1 text-left">
                  <span className="block truncate text-xs font-medium">
                    {user?.email}
                  </span>
                  <span className="block text-[10px] capitalize text-muted-foreground">
                    {user?.role}
                  </span>
                </span>
                <MoreVertical aria-hidden="true" className="ml-auto size-4" />
              </DropdownMenuTrigger>
              <DropdownMenuContent side="right" align="end" className="w-56">
                <DropdownMenuGroup>
                  <DropdownMenuLabel className="truncate">
                    {user?.email}
                  </DropdownMenuLabel>
                </DropdownMenuGroup>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={() => void logout()}
                  className="text-destructive focus:text-destructive"
                >
                  <LogOut aria-hidden="true" />
                  Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarFooter>
        </Sidebar>

        <SidebarInset className="workspace-main">
          <div className="mobile-workspace-bar">
            <SidebarTrigger className="sidebar-control" />
            <span>
              {isChat
                ? 'VaultRAG'
                : navigation.find((item) => item.href === location.pathname)
                    ?.name}
            </span>
          </div>
          {children ?? <Outlet />}
        </SidebarInset>
      </SidebarProvider>
    </div>
  );
}
