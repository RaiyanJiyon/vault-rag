import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { Link, Outlet, useLocation, useNavigate } from 'react-router';
import type { LucideIcon } from 'lucide-react';
import {
  FileText,
  Users,
  MessageSquarePlus,
  ShieldCheck,
  LogOut,
  Bell,
  Moon,
  Sun,
  ChevronDown,
  MoreHorizontal,
  Pin,
  Pencil,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  deleteConversation,
  fetchConversations,
  updateConversation,
} from '../services/conversations';
import type { ConversationSummary } from '../types/conversation';
import { Avatar, AvatarFallback, AvatarImage } from './ui/avatar';
import { Button } from './ui/button';
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from './ui/alert-dialog';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from './ui/dialog';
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
  SidebarTrigger,
  useSidebar,
} from './ui/sidebar';
import { Input } from './ui/input';
import { Tooltip, TooltipContent, TooltipTrigger } from './ui/tooltip';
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

function UserWorkspaceNavigation({ pathname }: { pathname: string }) {
  const { setOpenMobile } = useSidebar();
  const navigate = useNavigate();
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [renameTarget, setRenameTarget] = useState<ConversationSummary | null>(
    null
  );
  const [renameTitle, setRenameTitle] = useState('');
  const [renameError, setRenameError] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(
    null
  );
  const [actionError, setActionError] = useState('');
  const [mutatingConversationId, setMutatingConversationId] = useState<
    string | null
  >(null);

  const loadConversations = useCallback(
    async (nextPage = 1, append = false) => {
      try {
        const result = await fetchConversations(nextPage, 50);
        setConversations((current) =>
          append ? [...current, ...result.items] : result.items
        );
        setTotal(result.total);
        setPage(result.page);
      } catch {
        // The chat workspace remains usable when history cannot be loaded.
      }
    },
    []
  );

  useEffect(() => {
    queueMicrotask(() => void loadConversations());
    const refresh = () => void loadConversations();
    window.addEventListener('vaultrag:conversations-changed', refresh);
    return () =>
      window.removeEventListener('vaultrag:conversations-changed', refresh);
  }, [loadConversations]);

  const featureItems = [
    { name: 'New chat', href: '/chat/new', icon: MessageSquarePlus },
    { name: 'Documents', href: '/documents', icon: FileText },
  ];

  const openRename = (conversation: ConversationSummary) => {
    setRenameError('');
    setRenameTitle(conversation.title);
    setRenameTarget(conversation);
  };

  const handleRename = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const title = renameTitle.trim();
    if (!renameTarget || !title) {
      setRenameError('Enter a name for this chat.');
      return;
    }
    setMutatingConversationId(renameTarget.id);
    setRenameError('');
    try {
      await updateConversation(renameTarget.id, { title });
      setRenameTarget(null);
      await loadConversations();
    } catch (error) {
      setRenameError(
        error instanceof Error ? error.message : 'Could not rename this chat.'
      );
    } finally {
      setMutatingConversationId(null);
    }
  };

  const handlePin = async (conversation: ConversationSummary) => {
    setActionError('');
    setMutatingConversationId(conversation.id);
    try {
      await updateConversation(conversation.id, {
        is_pinned: !conversation.is_pinned,
      });
      await loadConversations();
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : 'Could not update this chat.'
      );
    } finally {
      setMutatingConversationId(null);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    const target = deleteTarget;
    setActionError('');
    setMutatingConversationId(target.id);
    try {
      await deleteConversation(target.id);
      setDeleteTarget(null);
      if (pathname === `/chat/${target.id}`) navigate('/chat/new');
      await loadConversations();
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : 'Could not delete this chat.'
      );
    } finally {
      setMutatingConversationId(null);
    }
  };

  const pinnedConversations = conversations.filter(
    (conversation) => conversation.is_pinned
  );
  const recentConversations = conversations.filter(
    (conversation) => !conversation.is_pinned
  );

  const renderConversation = (conversation: ConversationSummary) => {
    const isActive = pathname === `/chat/${conversation.id}`;
    const isMutating = mutatingConversationId === conversation.id;

    return (
      <SidebarMenuItem key={conversation.id} className="chat-history-item">
        <div
          className="chat-history-row"
          data-active={isActive}
          data-pinned={conversation.is_pinned}
        >
          <SidebarMenuButton
            render={
              <Link
                to={`/chat/${conversation.id}`}
                aria-current={isActive ? 'page' : undefined}
                onClick={() => setOpenMobile(false)}
              />
            }
            isActive={isActive}
            className="chat-history-link !w-auto min-w-0 flex-1"
          >
            <span>{conversation.title}</span>
          </SidebarMenuButton>

          <div className="chat-history-actions">
            <Tooltip>
              <TooltipTrigger
                render={
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={
                      conversation.is_pinned ? 'Unpin chat' : 'Pin chat'
                    }
                    title={conversation.is_pinned ? 'Unpin' : 'Pin'}
                    disabled={isMutating}
                    onClick={() => void handlePin(conversation)}
                    className="chat-history-action-button"
                  />
                }
              >
                <Pin
                  aria-hidden="true"
                  className={conversation.is_pinned ? 'fill-current' : ''}
                />
              </TooltipTrigger>
              <TooltipContent>
                {conversation.is_pinned ? 'Unpin' : 'Pin'}
              </TooltipContent>
            </Tooltip>

            <DropdownMenu>
              <Tooltip>
                <TooltipTrigger
                  render={
                    <DropdownMenuTrigger
                      render={
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon-sm"
                          aria-label={`More actions for ${conversation.title}`}
                          title="More"
                          disabled={isMutating}
                          className="chat-history-action-button"
                        >
                          <MoreHorizontal aria-hidden="true" />
                        </Button>
                      }
                    />
                  }
                />
                <TooltipContent>More</TooltipContent>
              </Tooltip>
              <DropdownMenuContent align="end" side="bottom">
                <DropdownMenuItem onClick={() => void handlePin(conversation)}>
                  <Pin aria-hidden="true" />
                  {conversation.is_pinned ? 'Unpin' : 'Pin'}
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => openRename(conversation)}>
                  <Pencil aria-hidden="true" />
                  Rename
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  variant="destructive"
                  onClick={() => setDeleteTarget(conversation)}
                >
                  <Trash2 aria-hidden="true" />
                  Delete
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </SidebarMenuItem>
    );
  };

  return (
    <>
      <SidebarGroup>
        <SidebarGroupLabel>Workspace</SidebarGroupLabel>
        <SidebarGroupContent>
          <SidebarMenu>
            {featureItems.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <SidebarMenuItem key={item.href}>
                  <SidebarMenuButton
                    render={
                      <Link
                        to={item.href}
                        aria-current={active ? 'page' : undefined}
                        onClick={() => setOpenMobile(false)}
                      />
                    }
                    isActive={active}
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

      {pinnedConversations.length > 0 && (
        <SidebarGroup className="group-data-[collapsible=icon]:hidden">
          <SidebarGroupLabel>Pinned</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {pinnedConversations.map(renderConversation)}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      )}

      <SidebarGroup className="group-data-[collapsible=icon]:hidden">
        <SidebarGroupLabel>Recents</SidebarGroupLabel>
        <SidebarGroupContent>
          <SidebarMenu>
            {recentConversations.map(renderConversation)}
            {conversations.length === 0 && (
              <li className="px-3 py-2 text-sm text-muted-foreground group-data-[collapsible=icon]:hidden">
                No chats yet
              </li>
            )}
            {conversations.length < total && (
              <SidebarMenuItem>
                <SidebarMenuButton
                  onClick={() => void loadConversations(page + 1, true)}
                  tooltip="Load more chats"
                >
                  <span>Load more</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )}
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>

      {actionError && (
        <p className="px-4 text-xs text-destructive" role="alert">
          {actionError}
        </p>
      )}

      <Dialog
        open={Boolean(renameTarget)}
        onOpenChange={(open) => {
          if (!open && mutatingConversationId !== renameTarget?.id) {
            setRenameTarget(null);
          }
        }}
      >
        {renameTarget && (
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Rename chat</DialogTitle>
              <DialogDescription>
                Choose a clear name so you can find this chat later.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={(event) => void handleRename(event)}>
              <label
                htmlFor="conversation-title"
                className="mb-2 block text-sm font-medium"
              >
                Chat name
              </label>
              <Input
                id="conversation-title"
                value={renameTitle}
                maxLength={120}
                autoFocus
                onChange={(event) => setRenameTitle(event.target.value)}
                aria-invalid={Boolean(renameError)}
                aria-describedby={renameError ? 'rename-chat-error' : undefined}
              />
              {renameError && (
                <p
                  id="rename-chat-error"
                  className="mt-2 text-sm text-destructive"
                  role="alert"
                >
                  {renameError}
                </p>
              )}
              <DialogFooter className="mt-4">
                <Button
                  type="button"
                  variant="outline"
                  disabled={mutatingConversationId === renameTarget.id}
                  onClick={() => setRenameTarget(null)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={mutatingConversationId === renameTarget.id}
                >
                  {mutatingConversationId === renameTarget.id
                    ? 'Saving…'
                    : 'Save name'}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        )}
      </Dialog>

      <AlertDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open && mutatingConversationId !== deleteTarget?.id) {
            setDeleteTarget(null);
          }
        }}
      >
        {deleteTarget && (
          <AlertDialogContent size="sm">
            <AlertDialogHeader>
              <AlertDialogTitle>Delete this chat?</AlertDialogTitle>
              <AlertDialogDescription>
                “{deleteTarget.title}” and its saved messages will be removed.
                This can’t be undone.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel
                disabled={mutatingConversationId === deleteTarget.id}
              >
                Cancel
              </AlertDialogCancel>
              <Button
                type="button"
                variant="destructive"
                disabled={mutatingConversationId === deleteTarget.id}
                onClick={() => void handleDelete()}
              >
                {mutatingConversationId === deleteTarget.id
                  ? 'Deleting…'
                  : 'Delete chat'}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        )}
      </AlertDialog>
    </>
  );
}

export function Layout({ children }: { children?: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const location = useLocation();
  const isChat =
    location.pathname === '/' || location.pathname.startsWith('/chat/');
  const canUseChat = user?.role === 'user' || user?.role === 'hr_manager';
  const [isDark, setIsDark] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.localStorage.getItem('vaultrag-theme') === 'dark'
  );

  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDark);
    window.localStorage.setItem('vaultrag-theme', isDark ? 'dark' : 'light');
  }, [isDark]);

  const navigation: NavigationItem[] = [
    { name: 'Documents', href: '/documents', icon: FileText },
    ...(isAdmin
      ? [
          { name: 'User management', href: '/admin/users', icon: Users },
          { name: 'Audit trail', href: '/admin/audit', icon: ShieldCheck },
        ]
      : []),
  ];
  const homePath = canUseChat
    ? '/chat/new'
    : isAdmin
      ? '/admin/users'
      : '/documents';
  const currentPage =
    navigation.find((item) => item.href === location.pathname)?.name ?? 'Home';
  const avatarSrc =
    user?.role === 'admin'
      ? '/avatar/admin_avatar.png'
      : user?.role === 'hr_manager'
        ? '/avatar/hr_avatar.png'
        : '/avatar/user_avatar.png';
  const roleLabel = user?.role.replaceAll('_', ' ') ?? 'User';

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
                  <img src="/logo.png" alt="" />
                </span>
                <span className="workspace-brand-name">VaultRAG</span>
              </Link>
            </div>
          </SidebarHeader>

          <SidebarContent>
            {canUseChat ? (
              <UserWorkspaceNavigation pathname={location.pathname} />
            ) : (
              <WorkspaceNavigation
                items={navigation}
                pathname={location.pathname}
              />
            )}
          </SidebarContent>

          <SidebarFooter className="p-3">
            <div className="workspace-account group-data-[collapsible=icon]:justify-center">
              <Avatar className="workspace-avatar">
                <AvatarImage src={avatarSrc} alt="" />
                <AvatarFallback>
                  {(user?.email?.[0] || 'U').toUpperCase()}
                </AvatarFallback>
              </Avatar>
              <span className="workspace-account-copy min-w-0 flex-1 group-data-[collapsible=icon]:hidden">
                <span className="workspace-account-email">{user?.email}</span>
                <span className="workspace-account-role">{roleLabel}</span>
              </span>
            </div>
          </SidebarFooter>
        </Sidebar>

        <SidebarInset className="workspace-main">
          <header className="workspace-topbar">
            <div className="workspace-topbar-start">
              <SidebarTrigger
                className="sidebar-control workspace-topbar-sidebar-control"
                aria-label="Toggle sidebar"
              />
              <Link to={homePath} className="workspace-topbar-home">
                Home
              </Link>
              {!isChat && (
                <>
                  <span className="workspace-topbar-divider">/</span>
                  <span className="workspace-topbar-current">
                    {currentPage}
                  </span>
                </>
              )}
              {isChat && (
                <span className="workspace-mode-indicator">
                  Auto <ChevronDown aria-hidden="true" />
                </span>
              )}
            </div>

            <div className="workspace-topbar-actions">
              <DropdownMenu>
                <DropdownMenuTrigger
                  render={
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label="Notifications"
                      title="Notifications"
                    />
                  }
                >
                  <Bell aria-hidden="true" />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
                  <DropdownMenuItem disabled>
                    No new notifications
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>

              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Use dark theme"
                aria-pressed={isDark}
                onClick={() => setIsDark(true)}
                className={isDark ? 'workspace-theme-active' : undefined}
              >
                <Moon aria-hidden="true" />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Use light theme"
                aria-pressed={!isDark}
                onClick={() => setIsDark(false)}
                className={!isDark ? 'workspace-theme-active' : undefined}
              >
                <Sun aria-hidden="true" />
              </Button>

              <DropdownMenu>
                <DropdownMenuTrigger
                  render={
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label="Account menu"
                      className="workspace-topbar-avatar-trigger"
                    />
                  }
                >
                  <Avatar className="size-8">
                    <AvatarImage src={avatarSrc} alt="" />
                    <AvatarFallback>
                      {(user?.email?.[0] || 'U').toUpperCase()}
                    </AvatarFallback>
                  </Avatar>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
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
            </div>
          </header>
          {children ?? <Outlet />}
        </SidebarInset>
      </SidebarProvider>
    </div>
  );
}
