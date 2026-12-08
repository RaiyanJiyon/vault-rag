import { RefreshCw } from 'lucide-react';
import { Button } from './ui/button';

interface RefreshButtonProps {
  onClick: () => void;
  isLoading?: boolean;
  disabled?: boolean;
}

export function RefreshButton({
  onClick,
  isLoading = false,
  disabled,
}: RefreshButtonProps) {
  return (
    <Button
      type="button"
      variant="outline"
      size="default"
      onClick={onClick}
      disabled={disabled ?? isLoading}
      className="gap-2 px-4"
    >
      <RefreshCw
        aria-hidden="true"
        className={`size-4 ${isLoading ? 'animate-spin' : ''}`}
      />
      Refresh
    </Button>
  );
}
