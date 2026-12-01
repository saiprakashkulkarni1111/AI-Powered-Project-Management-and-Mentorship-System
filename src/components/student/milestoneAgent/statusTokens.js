export const MILESTONE_STATUSES = ['Not Started', 'In Progress', 'Completed', 'Delayed'];
export const TASK_STATUSES = ['Pending', 'In Progress', 'Completed', 'Delayed'];
export const PRIORITY_OPTIONS = ['Critical', 'High', 'Medium', 'Low'];

export function getStatusBadgeVariant(status) {
  switch (status) {
    case 'Completed':
      return 'emerald';
    case 'In Progress':
      return 'glacier';
    case 'Delayed':
      return 'coral';
    case 'Pending':
      return 'amber';
    default:
      return 'slate';
  }
}

export function getPriorityBadgeVariant(priority) {
  switch (priority) {
    case 'Critical':
    case 'P0':
      return 'p0';
    case 'High':
    case 'P1':
      return 'p1';
    case 'Medium':
    case 'P2':
      return 'p2';
    default:
      return 'slate';
  }
}
