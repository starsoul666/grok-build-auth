import os
import unittest
from unittest.mock import Mock, patch

from xconsole_client.solver import SelfHostedTurnstileSolver, create_solver


class SelfHostedTurnstileSolverTests(unittest.TestCase):
    def test_solve_turnstile_returns_selfhosted_token(self):
        responses = [
            Mock(status_code=202, json=Mock(return_value={"task_id": "task-1"})),
            Mock(
                status_code=200,
                json=Mock(
                    return_value={
                        "status": "completed",
                        "solution": {"turnstile_token": "token-abc"},
                    }
                ),
            ),
        ]
        for response in responses:
            response.raise_for_status = Mock()

        with patch("xconsole_client.solver.requests.post", return_value=responses[0]) as post:
            with patch("xconsole_client.solver.requests.get", return_value=responses[1]) as get:
                solver = SelfHostedTurnstileSolver("http://127.0.0.1:8080", poll_interval=0)
                token = solver.solve_turnstile("https://accounts.x.ai/sign-up", "0x4site")

        self.assertEqual(token, "token-abc")
        post.assert_called_once()
        self.assertEqual(post.call_args.kwargs["json"]["sitekey"], "0x4site")
        get.assert_called_once_with("http://127.0.0.1:8080/v1/result/task-1", headers={}, timeout=30)

    def test_create_solver_uses_selfhosted_provider(self):
        env = {
            "CAPTCHA_PROVIDER": "selfhosted",
            "SOLVER_API_URL": "http://127.0.0.1:8080",
        }
        with patch.dict(os.environ, env, clear=True):
            solver = create_solver()

        self.assertIsInstance(solver, SelfHostedTurnstileSolver)


if __name__ == "__main__":
    unittest.main()
