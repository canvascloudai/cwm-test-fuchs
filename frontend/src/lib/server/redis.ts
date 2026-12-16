import "server-only";
import Redis from "ioredis";
import { config } from "./config";

const globalForRedis = globalThis as unknown as { adpRedis?: Redis };

export function redis(): Redis {
  if (!globalForRedis.adpRedis) {
    globalForRedis.adpRedis = new Redis(config().REDIS_URL, { lazyConnect: false, maxRetriesPerRequest: 2 });
  }
  return globalForRedis.adpRedis;
}
