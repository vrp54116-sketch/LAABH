export default async function apiRateLimit(_request, context) {
  return context.next();
}

export const config = {
  path: "/api/*",
  rateLimit: {
    windowLimit: 100,
    windowSize: 60,
    aggregateBy: ["ip", "domain"],
  },
};
