import express from "express";
import { z } from "zod";

const app = express();
app.use(express.json());

const EchoSchema = z.object({ message: z.string().min(1) });

app.get("/health", (_req, res) => res.json({ ok: true }));

app.post("/echo", (req, res) => {
  const parsed = EchoSchema.safeParse(req.body);
  if (!parsed.success) return res.status(400).json({ error: parsed.error.flatten() });
  return res.json({ echo: parsed.data.message });
});

const port = Number(process.env.PORT ?? 3000);
app.listen(port, () => console.log(`Listening on http://127.0.0.1:${port}`));
