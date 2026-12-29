import { BrowserRouter } from "react-router-dom";

import { AiAssistantProvider } from "@/contexts/AiAssistantContext";
import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AppRoutes } from "@/routes/AppRoutes";

export function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <AiAssistantProvider>
          <HealthProvider>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
          </HealthProvider>
        </AiAssistantProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}

export default App;
