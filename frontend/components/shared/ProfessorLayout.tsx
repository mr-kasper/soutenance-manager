// frontend/components/shared/ProfessorLayout.tsx
import React from 'react';


interface ProfessorLayoutProps {
  children: React.ReactNode;
  pageTitle: string;
  unreadCount: number;
}

export default function ProfessorLayout({ children, pageTitle, unreadCount }: ProfessorLayoutProps) {
  return (
    <div className="min-h-screen flex flex-col bg-gray-50">
      <Header pageTitle={pageTitle} unreadCount={unreadCount} />

      <main className="flex-grow max-w-7xl mx-auto w-full py-8 px-4 sm:px-6 lg:px-8">
        {children}
      </main>

      <Footer />
    </div>
  );
}

// Base components
const Header = ({ pageTitle, unreadCount }: { pageTitle: string, unreadCount: number }) => (
  <header className="bg-white shadow-md sticky top-0 z-10">
    <div className="max-w-7xl mx-auto py-4 px-4 sm:px-6 lg:px-8 flex justify-between items-center">
      <h1 className="text-xl font-bold text-gray-900">{pageTitle}</h1>
    </div>
  </header>
);

const Footer = () => (
  <footer className="bg-white border-t mt-10">
    <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 text-center text-gray-500 text-sm">
      &copy; 2024 Soutenance Manager
    </div>
  </footer>
);