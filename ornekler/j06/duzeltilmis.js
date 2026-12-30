const CANCELLABLE = new Set(['pending', 'paid']);

function cancelOrder(orders, session, orderId) {
  if (!session || !session.userId) {
    return { status: 401, error: 'login required' };
  }

  const order = orders.get(orderId);
  if (!order || order.userId !== session.userId) {
    return { status: 404, error: 'order not found' };
  }
  if (!CANCELLABLE.has(order.status)) {
    return { status: 409, error: 'order can no longer be cancelled' };
  }

  order.status = 'cancelled';
  return { status: 200, order: { id: order.id, status: order.status } };
}

module.exports = { cancelOrder };
