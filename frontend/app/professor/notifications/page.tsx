'use client'

import React from 'react';
import ProfessorLayout from '@/components/shared/ProfessorLayout';
import withAuth from '@/components/withAuth';
import { UserRole } from '@/types/soutenance';

// Component to display the full list of notifications
const NotificationListComponent = () => {
    return (
        <div className="bg-white p-6 rounded-lg shadow">
            <h2 className="text-2xl font-bold mb-4">Historique des Notifications</h2>
            <p className="text-gray-600">Liste complète de toutes les alertes et affectations.</p>
        </div>
    );
};

function ProfessorNotificationsPage() {
    // Simulation du nombre de notifs non lues pour le layout
    const unreadCount = 2;

    return (
        <ProfessorLayout pageTitle="Mes Notifications" unreadCount={unreadCount}>
            <NotificationListComponent />
        </ProfessorLayout>
    );
}

export default withAuth(ProfessorNotificationsPage, UserRole.Professor);