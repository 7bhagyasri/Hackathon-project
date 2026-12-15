export const CATEGORY_LABELS = {
  payment_friction: 'Payment Friction',
  delivery_uncertainty: 'Delivery Uncertainty',
  poor_recommendation: 'Poor Recommendations',
  product_uncertainty: 'Product Uncertainty',
  checkout_abandonment: 'Checkout Abandonment',
  none: 'No Blocking Friction',
};

export const CATEGORY_COLORS = {
  payment_friction: '#dc2626',
  delivery_uncertainty: '#d97706',
  poor_recommendation: '#db2777',
  product_uncertainty: '#7c3aed',
  checkout_abandonment: '#0284c7',
  none: '#10b981',
};

export function formatCategory(cat) {
  if (!cat) return 'Unanalyzed';
  return CATEGORY_LABELS[cat] || cat.replace(/_/g, ' ');
}

export function statusBadgeClass(status) {
  if (status === 'completed') return 'badge-low';
  if (status === 'abandoned') return 'badge-high';
  return 'badge-neutral';
}

export function priorityForScore(score) {
  if ((score || 0) >= 60) return 'high';
  if ((score || 0) >= 30) return 'medium';
  return 'low';
}

export const MOBILE_SIMULATION_STEPS = [
  {
    step: 1,
    event_type: 'search',
    page: '/search',
    detail: 'search("5G phone") — browsing intent only',
    risk_score: 5,
    risk_level: 'low',
    predicted_cause: 'Browsing (no friction yet)',
    in_session_trigger: null,
    csv_row: {
      event_type: 'search',
      page: '/search',
      product_name: 'NovaPhone 5G Pro',
      cart_value: 0,
      delta_sec: 0,
      metadata: '{"query":"5G phone"}',
    },
  },
  {
    step: 2,
    event_type: 'product_compare (x2)',
    page: '/compare',
    detail: 'Compared 2 smartphone models back-to-back',
    risk_score: 21,
    risk_level: 'low',
    predicted_cause: 'product_uncertainty rising (comparison hesitation)',
    in_session_trigger: 'Surface inline battery & 5G band spec badge',
    csv_row: {
      event_type: 'product_compare',
      page: '/compare',
      product_name: 'NovaPhone 5G Pro',
      cart_value: 0,
      delta_sec: 45,
      metadata: '{"compared":2}',
    },
  },
  {
    step: 3,
    event_type: 'add_to_cart',
    page: '/product',
    detail: 'Added NovaPhone 5G Pro ($499.00) to cart',
    risk_score: 30,
    risk_level: 'medium',
    predicted_cause: 'Cart committed ($499.00) — monitor checkout friction',
    in_session_trigger: 'Show transparent delivery & return assurance on cart',
    csv_row: {
      event_type: 'add_to_cart',
      page: '/product',
      product_name: 'NovaPhone 5G Pro',
      cart_value: 499.0,
      delta_sec: 30,
      metadata: '{}',
    },
  },
  {
    step: 4,
    event_type: 'shipping_info (+150s pause)',
    page: '/checkout/shipping',
    detail: 'Unexpected $25.00 shipping fee revealed + 150s dwell time',
    risk_score: 78,
    risk_level: 'high',
    predicted_cause: 'delivery_uncertainty (Unexpected Delivery Charge Shock)',
    in_session_trigger: 'Trigger Free Express Shipping waiver banner BEFORE exit!',
    csv_row: {
      event_type: 'shipping_info',
      page: '/checkout/shipping',
      product_name: 'NovaPhone 5G Pro',
      cart_value: 499.0,
      delta_sec: 150,
      metadata: '{"shipping_fee":25.0,"tax_added":true}',
    },
  },
];
