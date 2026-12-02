export function RequestError({ title, message, action, onRetry }) {
  return <div className="empty-state" role="alert"><strong>{title}</strong><p>{message}</p><button className="button button-quiet" onClick={onRetry}>{action}</button></div>
}
